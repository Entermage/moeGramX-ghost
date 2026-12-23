"""Compile actual patched TDLib policy and Java request methods with test doubles.
This does not test Telegram's servers, Android scheduling or genuine accounts.
"""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from test_chat_navigation import block
from test_preview_filter import run_java

ROOT = Path(__file__).resolve().parents[1]
TD_SOURCE = ROOT / "tdlib/source/td"
JAVA = ROOT / "app/src/main/java/org/thunderdog/challegram/telegram/Tdlib.java"

class GhostReadTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory(prefix="ghost-patched-policy-")
        cls.patched = Path(cls.temp.name)
        patch = ROOT / "patches/tdlib-ghost-mode.patch"
        for name in re.findall(r"^--- a/(.+)$", patch.read_text(), re.M):
            target = cls.patched / name
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(subprocess.check_output(["git", "-C", str(TD_SOURCE), "show", "HEAD:" + name]))
        subprocess.run(["git", "apply", str(patch)], cwd=cls.patched, check=True)
        cls.native = cls.patched / "td/telegram/MessagesManager.cpp"

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def test_pending_manual_read_cannot_unlock_other_reads(self):
        method = block(self.native, "static bool is_moex_ghost_read_blocked(")
        harness = r'''
#include <map>
#include <string>
#include <stdexcept>
#include <iostream>
#include <cstdint>
using int64 = int64_t;
struct OptionManager {
  std::map<std::string,bool> flags;
  std::map<std::string,std::string> values;
  bool get_option_boolean(const char *key) { return flags[key]; }
  std::string get_option_string(const char *key) { return values[key]; }
  void set_option_boolean(const char *key, bool value) { flags[key]=value; }
  void set_option_empty(const char *key) { values.erase(key); }
};
enum class DialogType { User, SecretChat, Chat, Channel, None };
struct DialogId { DialogType type; bool broadcast=false; DialogType get_type() { return type; } };
struct DialogManager { bool is_broadcast_channel(DialogId id) { return id.broadcast; } };
struct Td { OptionManager *option_manager_; DialogManager *dialog_manager_; };
#define UNREACHABLE() throw std::runtime_error("unreachable")
__METHOD__
int main() {
  OptionManager options;
  DialogManager dialogs;
  Td td{&options,&dialogs};
  for (auto key : {"x_moex_ghost_read_private","x_moex_ghost_read_groups","x_moex_ghost_read_channels"}) options.flags[key]=true;
  // Simulate an unrelated automatic ViewMessages arriving between SetOption and manual ViewMessages.
  options.flags["x_moex_ghost_read_allow_once"]=true;
  options.values["x_moex_ghost_read_once"]="-100123:52428800";
  int count=0;
  for (auto id : {DialogId{DialogType::User}, DialogId{DialogType::SecretChat}, DialogId{DialogType::Chat},
                 DialogId{DialogType::Channel}, DialogId{DialogType::Channel,true}}) {
    if (!is_moex_ghost_read_blocked(&td,id)) throw std::runtime_error("pending Read until unlocked an unrelated chat");
    count++;
  }
  options.flags["x_moex_ghost_read_groups"]=false;
  if (is_moex_ghost_read_blocked(&td,{DialogType::Chat})) throw std::runtime_error("disabled Ghost scope still blocked");
  std::cout << "Ghost default-read policy: " << count+1 << " checks passed\n";
}
'''.replace("__METHOD__", method)
        source = self.patched / "policy.cpp"
        source.write_text(harness)
        binary = self.patched / "policy"
        subprocess.run(["g++", "-std=c++17", "-o", str(binary), str(source)], check=True)
        subprocess.run([str(binary)], check=True)

    def test_preview_reads_reactions_only_outside_ghost_mode(self):
        method = block(self.native, "static bool is_moex_ghost_read_blocked(")
        view = block(self.native, "Status MessagesManager::view_messages(")
        flags = re.search(r"  bool is_dialog_history = .*?(?=  bool need_update_view_count)", view, re.S).group(0)
        self.assertEqual(re.findall(r"if \((\w+) && remove_message_unread_(?:reactions|poll_votes)\(", view),
                         ["need_read_reactions"] * 2)
        harness = r'''
#include <map>
#include <string>
#include <stdexcept>
#include <iostream>
struct OptionManager {
  std::map<std::string,bool> flags;
  bool get_option_boolean(const char *key) { return flags[key]; }
};
enum class DialogType { User, SecretChat, Chat, Channel, None };
struct DialogId { DialogType type; bool broadcast=false; DialogType get_type() { return type; } };
struct DialogManager { bool is_broadcast_channel(DialogId id) { return id.broadcast; } };
struct Td { OptionManager *option_manager_; DialogManager *dialog_manager_; };
enum class MessageSource { DialogHistory, MessageThreadHistory, ForumTopicHistory, MonoforumHistory,
                           HistoryPreview, DialogList, Search, DialogEventLog, Other };
#define UNREACHABLE() throw std::runtime_error("unreachable")
__METHOD__
bool reads_reactions(Td *td_, DialogId dialog_id, MessageSource source, bool force_read) {
__FLAGS__
  return need_read_reactions;
}
int main() {
  OptionManager options;
  DialogManager dialogs;
  Td td{&options,&dialogs};
  int count=0;
  auto expect = [&](bool value, const char *what) { if (!value) throw std::runtime_error(what); count++; };
  struct Scope { DialogId id; const char *key; };
  for (auto scope : {Scope{{DialogType::User},"x_moex_ghost_read_private"}, Scope{{DialogType::Chat},"x_moex_ghost_read_groups"},
                     Scope{{DialogType::Channel},"x_moex_ghost_read_groups"}, Scope{{DialogType::Channel,true},"x_moex_ghost_read_channels"}}) {
    options.flags.clear();
    expect(reads_reactions(&td,scope.id,MessageSource::HistoryPreview,false), "preview outside Ghost Mode follows TDLib");
    options.flags[scope.key]=true;
    expect(!reads_reactions(&td,scope.id,MessageSource::HistoryPreview,false), "preview in Ghost Mode read reactions");
    expect(reads_reactions(&td,scope.id,MessageSource::DialogHistory,false), "opened chat must still read reactions");
    expect(reads_reactions(&td,scope.id,MessageSource::ForumTopicHistory,false), "opened topic must still read reactions");
    expect(!reads_reactions(&td,scope.id,MessageSource::Search,false), "search read reactions");
  }
  std::cout << "Preview reactions policy: " << count << " checks passed\n";
}
'''.replace("__METHOD__", method).replace("__FLAGS__", flags)
        source = self.patched / "preview.cpp"
        source.write_text(harness)
        binary = self.patched / "preview"
        subprocess.run(["g++", "-std=c++17", "-o", str(binary), str(source)], check=True)
        subprocess.run([str(binary)], check=True)

    def test_upload_progress_follows_the_ghost_actions_option(self):
        # TDLib reports the progress of an upload on its own, past the check in sendChatAction
        upload = block(self.native, "void MessagesManager::on_send_dialog_action_timeout(")
        guard = upload.index('if (td_->option_manager_->get_option_boolean("x_moex_ghost_actions")) {')
        self.assertLess(guard, upload.index("send_dialog_action("))
        self.assertRegex(upload[guard:], r"^[^\n]*\n(?:\s*//[^\n]*\n)?\s*return;\n")

    def test_manual_token_is_exact_target_and_single_use(self):
        method = block(self.native, "static bool consume_moex_ghost_read_once(")
        harness = r'''
#include <string>
#include <sstream>
#include <stdexcept>
#include <iostream>
#include <cstdint>
using int64 = int64_t;
struct OptionManager {
  std::string value;
  std::string get_option_string(const char *) { return value; }
  void set_option_empty(const char *) { value.clear(); }
};
struct Td { OptionManager *option_manager_; };
struct Builder {
  std::ostringstream stream;
  template<class T> Builder &operator<<(T v) { stream << v; return *this; }
  friend bool operator!=(const std::string &s, const Builder &b) { return s != b.stream.str(); }
};
#define PSTRING() Builder()
__METHOD__
int main() {
  OptionManager options;
  Td td{&options};
  int checks=0;
  auto expect = [&](bool value) { if(!value) throw std::runtime_error("scoped token failed"); checks++; };
  for (auto token : {"", "true", "-100123", "-100123:52428801", "100123:52428800",
                     "-100123:52428800:extra", " -100123:52428800", "0:52428800", "-100123:0"}) {
    options.value=token;
    expect(!consume_moex_ghost_read_once(&td,-100123,52428800));
  }
  options.value="-100123:52428800";
  expect(!consume_moex_ghost_read_once(&td,-100124,52428800));
  expect(!consume_moex_ghost_read_once(&td,-100123,52428801));
  expect(options.value=="-100123:52428800");
  expect(consume_moex_ghost_read_once(&td,-100123,52428800));
  expect(options.value.empty());
  expect(!consume_moex_ghost_read_once(&td,-100123,52428800));
  options.value="0:0";
  expect(!consume_moex_ghost_read_once(&td,0,0));
  options.value="9223372036854775807:9223372036854775807";
  expect(consume_moex_ghost_read_once(&td,INT64_MAX,INT64_MAX));
  std::cout << "Scoped manual token: " << checks << " production-policy checks passed\n";
}
'''.replace("__METHOD__", method)
        source = self.patched / "token.cpp"
        source.write_text(harness)
        binary = self.patched / "token"
        subprocess.run(["g++", "-std=c++17", "-o", str(binary), str(source)], check=True)
        subprocess.run([str(binary)], check=True)

    def test_only_targeted_history_request_can_bypass_ghost(self):
        view = block(self.native, "Status MessagesManager::view_messages(")
        self.assertIn("force_read && source == MessageSource::DialogHistory", view)
        self.assertIn("message_ids.size() == 1 && message_ids[0] == max_message_id", view)
        self.assertIn('consume_moex_ghost_read_once(td_, get_chat_id_object(dialog_id, "moex manual read"), max_message_id.get())', view)
        self.assertEqual(self.native.read_text().count("read_history_on_server(d, server_message_id, true)"), 1)
        header = (self.native.parent / "MessagesManager.h").read_text()
        self.assertIn("bool allow_in_ghost_mode = false", header)
        read = block(self.native, "void MessagesManager::read_history_on_server(")
        self.assertIn("!allow_in_ghost_mode && is_moex_ghost_read_blocked", read)
        for name in ("MessagesManager.cpp", "ForumTopicManager.cpp", "SavedMessagesManager.cpp"):
            self.assertNotIn("x_moex_ghost_read_allow_once", (self.native.parent / name).read_text())

    def test_hidden_mention_is_read_under_ghost_mode_unless_someone_sees_it(self):
        opened = block(self.native, "Status MessagesManager::open_message_content(")
        only_mention = re.search(r"bool is_only_mention = (.*?);", opened, re.S).group(1)
        self.assertRegex(opened, r"read_message_contents_on_server\(dialog_id, \{m->message_id\}, 0, Auto\(\), false,\s*is_only_mention\);")
        query = (self.native.parent / "MessageQueryManager.h").read_text()
        self.assertRegex(query, r"read_message_contents_on_server\([^;]*bool skip_log_event = false,\s*bool allow_in_ghost_mode = false\);")
        result = self.compile_and_run("mention", '''
#include <iostream>
enum class MessageContentType{Text,Photo,VoiceNote,VideoNote,LiveLocation};struct Ttl{bool set;bool is_empty()const{return !set;}};struct Message{bool contains_unread_mention;Ttl ttl;};
int main(){int allowed=0;for(bool mention:{false,true})for(bool ttl:{false,true})for(auto content_type:{MessageContentType::Text,MessageContentType::Photo,MessageContentType::VoiceNote,MessageContentType::VideoNote,MessageContentType::LiveLocation}){
 Message message{mention,{ttl}};auto m=&message;bool result=__EXPRESSION__;bool expected=mention&&!ttl&&(content_type==MessageContentType::Text||content_type==MessageContentType::Photo);
 if(result!=expected){std::cerr<<"played, destroyed or watched messages would show";return 1;}allowed+=result;}std::cout<<allowed;}
'''.replace("__EXPRESSION__", only_mention))
        self.assertEqual((result.returncode, result.stdout), (0, "2"), result.stderr)

    def test_live_location_is_not_reported_under_ghost_mode(self):
        # Its mention is read with the request that tells the sender it is watched, also when it is only seen.
        view = block(self.native, "Status MessagesManager::view_messages(")
        rule = re.search(r"(bool is_ghost_live_location =.*?;)\s*if \((.*?) &&\s*update_message_contains_unread_mention", view, re.S)
        result = self.compile_and_run("live", '''
#include <iostream>
enum class MessageContentType{Text,VoiceNote,VideoNote,LiveLocation};static bool ghost;static bool is_moex_ghost_read_blocked(int,int){return ghost;}
int main(){int td_=0,dialog_id=0;for(bool g:{false,true})for(bool need_read:{false,true})for(auto message_content_type:{MessageContentType::Text,MessageContentType::VoiceNote,MessageContentType::VideoNote,MessageContentType::LiveLocation}){ghost=g;
 __RULE__ bool read=__CONDITION__;bool expected=need_read&&(message_content_type==MessageContentType::Text||message_content_type==MessageContentType::LiveLocation&&!g);if(read!=expected){std::cerr<<"wrong";return 1;}}}
'''.replace("__RULE__", rule.group(1)).replace("__CONDITION__", rule.group(2)))
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_opened_live_location_keeps_its_mention_under_ghost_mode(self):
        # Read here only, the server would never be told, not even after Ghost Mode is switched off.
        opened = block(self.native, "Status MessagesManager::open_message_content(")
        rule = re.search(r"(bool is_ghost_live_location =.*?;)\s*if \((!is_ghost_live_location) && read_message_content\(", opened, re.S)
        result = self.compile_and_run("live_opened", '''
#include <iostream>
enum class MessageContentType{Text,VoiceNote,LiveLocation};static bool ghost;static bool is_moex_ghost_read_blocked(int,int){return ghost;}struct Message{bool contains_unread_mention;};
int main(){int td_=0,dialog_id=0;for(bool g:{false,true})for(bool mention:{false,true})for(auto content_type:{MessageContentType::Text,MessageContentType::VoiceNote,MessageContentType::LiveLocation}){ghost=g;Message message{mention};auto m=&message;
 __RULE__ bool read=__CONDITION__;if(read==(g&&mention&&content_type==MessageContentType::LiveLocation)){std::cerr<<"wrong";return 1;}}}
'''.replace("__RULE__", rule.group(1)).replace("__CONDITION__", rule.group(2)))
        self.assertEqual(result.returncode, 0, result.stderr)

    def compile_and_run(self, name, source):
        path = self.patched / (name + ".cpp")
        path.write_text(source)
        binary = self.patched / name
        subprocess.run(["g++", "-std=c++17", "-Wall", "-Wno-unused", "-o", str(binary), str(path)], check=True)
        return subprocess.run([str(binary)], capture_output=True, text=True)

    def replayed_reads(self, change=None):
        methods = "\n".join(block(self.native, signature) for signature in (
            "void MessagesManager::read_history_on_server_impl(", "void MessagesManager::read_message_thread_history_on_server_impl("))
        if change:
            self.assertIn(change[0], methods)
            methods = methods.replace(*change)
        return self.compile_and_run("replay", r'''
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <utility>
using int32=int32_t;using int64=int64_t;using uint64=uint64_t;
struct Unit{};template<class T>struct Result{};
template<class T>struct Promise{void set_value(T){}};
struct PromiseCreator{template<class F>static Promise<Unit>lambda(F){return {};}};
struct MessageId{int64 id=0;MessageId()=default;MessageId(int64 n):id(n){}bool is_valid()const{return id>0;}int64 get()const{return id;}MessageId get_prev_server_message_id()const{return *this;}
 bool operator==(MessageId o)const{return id==o.id;}bool operator>(MessageId o)const{return id>o.id;}};
std::ostream&operator<<(std::ostream&s,MessageId m){return s<<m.id;}
enum class DialogType{User,Chat,Channel,SecretChat,None};enum class AccessRights{Read};
struct DialogId{DialogType type;DialogType get_type()const{return type;}int get_channel_id()const{return 1;}int get_secret_chat_id()const{return 1;}bool operator<(DialogId o)const{return type<o.type;}};
std::ostream&operator<<(std::ostream&s,DialogId){return s;}
struct Reply{MessageId last_read_inbox_message_id_;};struct Message{int32 date=0;Reply reply_info;};
struct Dialog{DialogId dialog_id;MessageId last_read_inbox_message_id;int32 last_read_inbox_message_date=0;bool need_repair_server_unread_count=false;int order=0,server_unread_count=0;};
int64 sent=-1;
struct ReadHistoryQuery{ReadHistoryQuery*operator->(){return this;}void send(DialogId,MessageId m){sent=m.id;}};
struct ReadChannelHistoryQuery{ReadChannelHistoryQuery*operator->(){return this;}void send(int,MessageId m){sent=m.id;}};
struct ReadDiscussionQuery{ReadDiscussionQuery*operator->(){return this;}void send(DialogId,MessageId,MessageId m){sent=m.id;}};
struct DialogManager{bool have_input_peer(DialogId,bool,AccessRights){return true;}};
struct AuthManager{bool is_bot(){return false;}};
struct Td{bool ghost=false;DialogManager dialogs;DialogManager*dialog_manager_=&dialogs;AuthManager auth;AuthManager*auth_manager_=&auth;template<class T,class P>T create_handler(P){return {};}};
bool is_moex_ghost_read_blocked(Td*td,DialogId){return td->ghost;}
struct SecretChatsManager{void send_read_history(int,int32,Promise<Unit>){}};
struct Global{int secret_chats_manager(){return 0;}bool close_flag(){return false;}}global;Global*G(){return &global;}
template<class M>void send_closure(int,M,int,int32 date,Promise<Unit>){sent=date;}
template<class A,class M,class...R>void send_closure(A,M,R...){}
struct LogEventId{uint64 log_event_id=1,generation=0;};
#define CHECK(x) if(!(x))throw std::runtime_error(#x)
#define LOG(x) std::ostringstream()
#define UNREACHABLE() throw std::runtime_error("unreachable")
struct MessagesManager{
 Td*td_;std::map<int64,Message>messages;std::map<DialogId,std::map<int64,LogEventId>>read_history_log_event_ids_;
 int actor_id(MessagesManager*){return 0;}bool need_unread_counter(int){return true;}void repair_server_unread_count(DialogId,int,const char*){}
 Message*get_message_force(Dialog*,MessageId id,const char*){CHECK(id.is_valid());auto it=messages.find(id.id);return it==messages.end()?nullptr:&it->second;}
 void on_read_history_finished(DialogId,MessageId,uint64);
 void read_history_on_server_impl(Dialog*,MessageId,bool is_from_binlog=false);
 void read_message_thread_history_on_server_impl(Dialog*,MessageId,MessageId,bool is_from_binlog=false);
};
__METHODS__
int main(){
 int checks=0;auto expect=[&](int64 value,const char*why){++checks;if(sent!=value){std::cerr<<why<<": "<<sent<<" instead of "<<value<<"\n";exit(1);}sent=-1;};
 Td td;MessagesManager m{&td};m.messages[10].date=1010;m.messages[50].date=1050;m.messages[5].reply_info.last_read_inbox_message_id_=MessageId(50);
 for(auto type:{DialogType::User,DialogType::Chat,DialogType::Channel}){
  Dialog d{DialogId{type},MessageId(50)};
  td.ghost=true;m.read_history_on_server_impl(&d,MessageId(10),true);expect(10,"a replayed read covered messages read under Ghost Mode");
  m.read_history_on_server_impl(&d,MessageId());expect(50,"Read until here follows the local position");
  td.ghost=false;m.read_history_on_server_impl(&d,MessageId(10),true);expect(50,"without Ghost Mode a replay sends the latest position");
 }
 Dialog secret{DialogId{DialogType::SecretChat},MessageId(50),1010};
 td.ghost=true;m.read_history_on_server_impl(&secret,MessageId(),true);expect(1010,"a replayed secret chat read covered messages read under Ghost Mode");
 td.ghost=false;m.read_history_on_server_impl(&secret,MessageId(),true);expect(1050,"without Ghost Mode the latest date is sent");
 Dialog channel{DialogId{DialogType::Channel},MessageId(50)};
 td.ghost=true;m.read_message_thread_history_on_server_impl(&channel,MessageId(5),MessageId(10),true);expect(10,"a replayed thread read covered messages read under Ghost Mode");
 td.ghost=false;m.read_message_thread_history_on_server_impl(&channel,MessageId(5),MessageId(10),true);expect(50,"without Ghost Mode the thread sends the latest position");
 std::cout<<"Replayed reads: "<<checks<<" production-method checks passed\n";
}
'''.replace("__METHODS__", methods))

    def test_restart_does_not_send_reads_made_under_ghost_mode(self):
        result = self.replayed_reads()
        self.assertEqual(result.returncode, 0, result.stderr)
        print(result.stdout.strip())

    def test_negative_restart_sends_local_position(self):
        result = self.replayed_reads(("bool is_exact = is_from_binlog && ", "bool is_exact = false && "))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("covered messages read under Ghost Mode", result.stderr)

    def test_hidden_status_keeps_the_real_online_state(self):
        online = self.patched / "td/telegram/OnlineManager.cpp"
        methods = "\n".join(block(online, signature) for signature in (
            "void OnlineManager::on_online_updated(", "void OnlineManager::on_update_status_success(",
            "bool OnlineManager::is_online(", "void OnlineManager::set_is_online("))
        methods += "\n" + block(self.patched / "td/telegram/UserManager.cpp", "void UserManager::on_my_hidden_online_changed(")
        result = self.compile_and_run("online", r'''
#include <cstdint>
#include <iostream>
#include <map>
#include <sstream>
#include <stdexcept>
#include <string>
#include <vector>
using int32=int32_t;using std::string;using std::to_string;
struct Pmc{std::map<string,string>values;void set(string k,string v){values[k]=v;}}pmc;
struct Db{Pmc*get_binlog_pmc(){return &pmc;}}db;
struct Global{bool closing=false;int32 now=100000;bool close_flag(){return closing;}int32 unix_time(){return now;}Db*td_db(){return &db;}int get_option_integer(const char*,int d){return d;}}global;
Global*G(){return &global;}
#define LOG(x) std::ostringstream()
#define VLOG(x) std::ostringstream()
struct AuthManager{bool authorized=true,bot=false;bool is_authorized(){return authorized;}bool is_bot(){return bot;}};
struct OptionManager{bool ghost=false;bool get_option_boolean(const string&k){if(k!="x_moex_ghost_online")throw std::runtime_error(k);return ghost;}};
struct UserManager{int32 was_online_local_=0;std::vector<bool>statuses;void set_my_online_status(bool on,bool,bool){statuses.push_back(on);was_online_local_=G()->unix_time()+(on?300:-1);}void on_my_hidden_online_changed(bool);};
std::vector<bool>sent;
struct NetQueryRef{bool full=false;bool empty()const{return !full;}};void cancel_query(NetQueryRef&){}
struct UpdateStatusQuery{NetQueryRef send(bool offline){sent.push_back(!offline);return {true};}};
struct Td{AuthManager auth;AuthManager*auth_manager_=&auth;OptionManager options;OptionManager*option_manager_=&options;UserManager users;UserManager*user_manager_=&users;UpdateStatusQuery query;template<class T>T*create_handler(){return &query;}};
struct Timeout{bool on=false;template<class F>void set_callback(F){}void set_callback_data(void*){}void set_timeout_in(double){on=true;}void cancel_timeout(){on=false;}};
struct OnlineManager{Td*td_;bool is_online_=false,is_status_online_=false;NetQueryRef update_status_query_;Timeout online_timeout_;static void on_online_timeout_callback(void*){}
 void on_online_updated(bool,bool);void on_update_status_success(bool);bool is_online()const;void set_is_online(bool);};
__METHODS__
int main(){
 int checks=0;auto expect=[&](bool ok,const char*why){++checks;if(!ok){std::cerr<<why<<"\n";exit(1);}};
 {Td td;OnlineManager m{&td};m.set_is_online(true);m.set_is_online(true);expect(m.is_online()&&sent==std::vector<bool>{true}&&m.online_timeout_.on,"without Ghost Mode the status is sent once");
  m.set_is_online(false);expect(!m.is_online()&&sent==std::vector<bool>({true,false})&&!m.online_timeout_.on,"and the end of it");}
 sent.clear();
 {Td td;td.options.ghost=true;OnlineManager m{&td};m.set_is_online(true);
  expect(m.is_online(),"the application must know that it is used");expect(sent.empty()&&td.users.statuses.empty()&&!m.online_timeout_.on,"a hidden status reached the server");
  global.now+=1000;m.set_is_online(false);expect(!m.is_online()&&sent.empty()&&td.users.statuses.empty(),"a hidden status reached the server");
  expect(td.users.was_online_local_==global.now-1&&pmc.values["my_was_online_local"]==to_string(global.now-1),"this device was used last: notifications must not wait for another one");
  global.now+=50;m.set_is_online(false);expect(td.users.was_online_local_==global.now-51,"a repeated state changes nothing");}
 {Td td;OnlineManager m{&td};m.set_is_online(true);sent.clear();td.options.ghost=true;m.set_is_online(true);
  expect(m.is_online()&&sent==std::vector<bool>{false}&&!m.online_timeout_.on,"turning Ghost Mode on ends the shown status only");
  td.options.ghost=false;m.set_is_online(true);expect(sent==std::vector<bool>({false,true}),"turning it off shows it again");}
 {Td td;td.options.ghost=true;td.auth.authorized=false;OnlineManager m{&td};m.set_is_online(true);expect(td.users.was_online_local_==0,"nothing is saved without a login");td.auth_manager_=nullptr;m.set_is_online(false);expect(!m.is_online(),"no crash before the login exists");}
 std::cout<<"Hidden online status: "<<checks<<" production-method checks passed\n";
}
'''.replace("__METHODS__", methods))
        self.assertEqual(result.returncode, 0, result.stderr)
        print(result.stdout.strip())

    def test_channel_reload_keeps_the_local_read_position(self):
        source = block(self.native, "void MessagesManager::on_get_channel_dialog(")
        start = source.index("  if (d->last_read_inbox_message_id > read_inbox_max_message_id && is_moex_ghost_read_blocked(td_, dialog_id)) {")
        code = source[start:source.index("  if (d->server_unread_count != server_unread_count ||", start)]
        result = self.compile_and_run("gap", r'''
#include <algorithm>
#include <iostream>
using int32=int;using std::min;
struct ServerId{int id;int get()const{return id;}};
struct MessageId{int id=0;bool operator>(MessageId o)const{return id>o.id;}ServerId get_server_message_id()const{return {id};}MessageId get_prev_server_message_id()const{return *this;}};
struct Dialog{MessageId last_read_inbox_message_id;};
bool ghost;bool is_moex_ghost_read_blocked(int,int){return ghost;}
void apply(Dialog*d,MessageId last_message_id,MessageId&read_inbox_max_message_id,int32&server_unread_count){int td_=0,dialog_id=0;
__CODE__
}
int main(){
 struct Case{bool ghost;int local,last,server,count,read,left;const char*why;};
 int checks=0;
 for(auto c:{Case{true,150,170,100,60,150,20,"the local position stays and at most the newer messages are unread"},Case{true,150,150,100,40,150,0,"everything was read locally"},
   Case{true,150,170,100,5,150,5,"the server knows of fewer unread messages"},Case{true,150,170,160,8,160,8,"read further on another device"},Case{false,150,170,100,60,100,60,"without Ghost Mode the server decides"}}){
  ghost=c.ghost;Dialog d{{c.local}};MessageId read{c.server};int32 count=c.count;apply(&d,{c.last},read,count);++checks;
  if(read.id!=c.read||count!=c.left){std::cerr<<c.why<<": "<<read.id<<" "<<count<<"\n";return 1;}
 }
 std::cout<<"Channel reload under Ghost Mode: "<<checks<<" cases passed\n";
}
'''.replace("__CODE__", code))
        self.assertEqual(result.returncode, 0, result.stderr)
        print(result.stdout.strip())

    def test_local_reads_do_not_ask_for_the_unread_count(self):
        inbox = block(self.native, "void MessagesManager::read_history_inbox(Dialog *d,")
        self.assertRegex(inbox, r"if \(!is_local_only && [^{]*\{\s*d->need_repair_server_unread_count = true;")
        self.assertIn('read_history_inbox(d, last_read_message_id, -1, "read_dialog_inbox", ghost_read);',
                      block(self.native, "void MessagesManager::read_dialog_inbox("))
        votes = block(self.patched / "td/telegram/MessageQueryManager.cpp", "void MessageQueryManager::read_message_poll_votes_on_server(")
        self.assertIn("std::move(promise), false, true);", votes)
        monoforum = block(self.patched / "td/telegram/SavedMessagesManager.cpp", "void SavedMessagesManager::read_monoforum_topic_messages(")
        self.assertIn("x_moex_ghost_read_groups", monoforum)
        self.assertNotIn("x_moex_ghost_read_private", monoforum)

    def test_manual_read_keeps_same_client_when_account_restarts(self):
        method = "\n".join(block(JAVA, signature) for signature in (
            "public void readMessageOnServer (", "private void readMessageOnServer ("))
        method = method.replace("@Nullable ", "").replace("@NonNull ", "")
        run_java({"ManualReadHarness.java": r'''
import java.util.*;
public class ManualReadHarness {
  static final String MOEX_GHOST_READ_ONCE_OPTION="x_moex_ghost_read_once";
  static class TdApi {
    static class Object { int getConstructor() { return 0; } }
    static class Error extends Object { static final int CONSTRUCTOR=1; Error(int code,String text){} int getConstructor(){return 1;} }
    static class SetOption extends Object { String name; Object value; SetOption(String n,Object v){name=n;value=v;} }
    static class OptionValueBoolean extends Object { boolean value; OptionValueBoolean(boolean v){value=v;} }
    static class OptionValueString extends Object { String value; OptionValueString(String v){value=v;} }
    static class OptionValueEmpty extends Object {}
    static class MessageSourceChatHistory extends Object {}
    static class ViewMessages extends Object {
      long chatId; long[] messageIds; boolean forceRead;
      ViewMessages(long c,long[] m,Object s,boolean force){chatId=c;messageIds=m;forceRead=force;}
    }
  }
  static class Client {
    interface ResultHandler { void onResult(TdApi.Object result); }
    List<TdApi.Object> sent=new ArrayList<>();
    Queue<ResultHandler> pending=new ArrayDeque<>();
    void send(TdApi.Object f,ResultHandler h){sent.add(f);pending.add(h);}
    void reply(){pending.remove().onResult(new TdApi.Object());}
    void reply(TdApi.Object result){pending.remove().onResult(result);}
  }
  Client current=new Client(); int finished, errors, cleanupErrors; boolean throwOnResult;
  interface LocalReadCondition { boolean isValid(); }
  Client client(){return current;}
  void enqueueGhostReadOperation(Runnable r){r.run();}
  void finishGhostReadOperation(){finished++;}
  Client.ResultHandler messageHandler(){return r->{
    if(r instanceof TdApi.Error) errors++;
    if(throwOnResult) throw new IllegalStateException("UI handler failed");
  };}
  Client.ResultHandler okHandler(){return r->{if(r instanceof TdApi.Error) cleanupErrors++;};}
  __METHOD__
  static void check(boolean value,String text){if(!value)throw new AssertionError(text);}
  public static void main(String[] args) {
    ManualReadHarness h=new ManualReadHarness();
    Client original=h.current;
    h.readMessageOnServer(-100123L,52428800L);
    h.current=new Client();
    original.reply();
    check(original.sent.size()==2,"manual ViewMessages escaped to a replacement client");
    check(h.current.sent.isEmpty(),"replacement client received an old operation");
    TdApi.SetOption option=(TdApi.SetOption)original.sent.get(0);
    check(option.name.equals(MOEX_GHOST_READ_ONCE_OPTION),"manual permission must be scoped, not global");
    check(((TdApi.OptionValueString)option.value).value.equals("-100123:52428800"),"chat and message must bind the token");
    TdApi.ViewMessages view=(TdApi.ViewMessages)original.sent.get(1);
    check(view.chatId==-100123L && view.messageIds[0]==52428800L && view.forceRead,"manual target changed");
    original.reply();
    check(original.sent.size()==3,"same original client must clear its token");
    check(((TdApi.SetOption)original.sent.get(2)).value instanceof TdApi.OptionValueEmpty,"token not cleared");
    original.reply();
    check(h.finished==1 && h.current.sent.isEmpty(),"queue completion or client isolation failed");
    for(int failureAt=0; failureAt<3; failureAt++){
      ManualReadHarness failure=new ManualReadHarness();
      failure.readMessageOnServer(-100123L,52428800L);
      failure.current.reply(failureAt==0 ? new TdApi.Error(500,"closed") : new TdApi.Object());
      if(failureAt>0) {
        failure.current.reply(failureAt==1 ? new TdApi.Error(400,"missing") : new TdApi.Object());
        check(((TdApi.SetOption)failure.current.sent.get(2)).value instanceof TdApi.OptionValueEmpty,"failed view must clear token");
        failure.current.reply(failureAt==2 ? new TdApi.Error(500,"closed") : new TdApi.Object());
      }
      check(failure.finished==1 && failure.current.pending.isEmpty(),"error stranded operation queue");
      check(failure.errors==(failureAt<2?1:0),"operation error not reported");
      check(failure.cleanupErrors==(failureAt==2?1:0),"cleanup error not reported");
      if(failureAt==0) check(failure.current.sent.size()==1,"failed permission must not read");
    }
    ManualReadHarness throwing=new ManualReadHarness();
    throwing.readMessageOnServer(-100123L,52428800L);
    throwing.throwOnResult=true;
    boolean caught=false;
    try{throwing.current.reply(new TdApi.Error(500,"closed"));}
    catch(IllegalStateException expected){caught=true;}
    check(caught && throwing.finished==1,"throwing UI handler stranded queue");
    System.out.println("Manual-read client isolation and error cleanup: production-method checks passed");
  }
}
'''.replace("__METHOD__", method)}, "ManualReadHarness")

if __name__ == "__main__":
    unittest.main()
