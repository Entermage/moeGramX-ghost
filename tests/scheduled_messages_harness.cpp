// Runs TDLib's scheduled message synchronization with doubles for the server, storage and updates.
#include <algorithm>
#include <cstdint>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using int32 = int32_t;
using uint32 = uint32_t;
using int64 = int64_t;
using std::unique_ptr;
using std::vector;
template <class T> using tl_object_ptr = std::unique_ptr<T>;
template <class K, class V, class H = void> using FlatHashMap = std::map<K, V>;
namespace td {
template <class V, class T> bool contains(const V &v, const T &value) {
  return std::find(v.begin(), v.end(), value) != v.end();
}
}  // namespace td
template <class T, class F> bool table_remove_if(T &table, F &&func) {
  bool removed = false;
  for (auto it = table.begin(); it != table.end();) {
    if (func(*it)) {
      it = table.erase(it);
      removed = true;
    } else {
      ++it;
    }
  }
  return removed;
}
struct Sink { template <class T> Sink &operator<<(const T &) { return *this; } };
Sink checked(bool condition, const char *message) {
  if (!condition) throw std::runtime_error(message);
  return {};
}
#define CHECK(x) checked(static_cast<bool>(x), #x)
#define LOG(...) Sink{}

struct Unit {};
template <class T = Unit> struct Promise { std::function<void(T)> f; };
struct PromiseCreator { template <class F> static F lambda(F f) { return f; } };

enum class DialogType { User, SecretChat };
struct DialogId {
  DialogType get_type() const { return DialogType::User; }
};
struct ScheduledServerMessageId {
  int32 id = 0;
  int32 get() const { return id; }
  bool operator==(ScheduledServerMessageId o) const { return id == o.id; }
  bool operator<(ScheduledServerMessageId o) const { return id < o.id; }
};
struct ScheduledServerMessageIdHash {};
struct MessageId {
  int32 server = 0;  // 0 = yet unsent
  int32 date = 0;
  bool is_scheduled_server() const { return server != 0; }
  bool is_valid_scheduled() const { return date > 0; }
  ScheduledServerMessageId get_scheduled_server_message_id() const { return {server}; }
  int64 get() const { return static_cast<int64>(date) * 1000 + server; }
  bool operator<(MessageId o) const { return get() < o.get(); }
};
struct MessageFullId { MessageId id; MessageId get_message_id() const { return id; } };
namespace telegram_api {
struct Message { MessageId id; };
}
struct Message { MessageId message_id; };
struct ScheduledMessages {
  std::map<MessageId, unique_ptr<Message>> scheduled_messages_;
  std::map<ScheduledServerMessageId, int32> scheduled_message_date_;
};
struct Dialog {
  unique_ptr<ScheduledMessages> scheduled_messages = std::make_unique<ScheduledMessages>();
  uint32 scheduled_messages_sync_generation = 0;
  bool sent_scheduled_messages = true;
};
struct MessageDbDialogMessage {};
struct MessageDbAsync { template <class... A> void get_scheduled_messages(A &&...) {} };
struct TdDb { MessageDbAsync db; MessageDbAsync *get_message_db_async() { return &db; } };
struct Global {
  TdDb db;
  bool use_message_database() const { return true; }
  TdDb *td_db() { return &db; }
} global;
Global *G() { return &global; }
template <class... A> void send_closure(A &&...) {}

struct GetAllScheduledMessagesQuery {
  uint32 generation = 0;
  vector<ScheduledServerMessageId> known;
  void send(DialogId, int64, uint32 g, vector<ScheduledServerMessageId> &&k) {
    generation = g;
    known = std::move(k);
  }
};
struct Td {
  std::shared_ptr<GetAllScheduledMessagesQuery> query;
  template <class Q> std::shared_ptr<Q> create_handler(Promise<Unit> &&) {
    return query = std::make_shared<Q>();
  }
};

class MessagesManager {
 public:
  Td td;
  Td *td_ = &td;
  Dialog dialog;
  uint32 scheduled_messages_sync_generation_ = 1;
  std::map<int, vector<Promise<Unit>>> load_scheduled_messages_from_database_queries;
  struct Queries { std::map<int, vector<Promise<Unit>>> m; vector<Promise<Unit>> &operator[](DialogId) { return m[0]; } }
      load_scheduled_messages_from_database_queries_;
  vector<int64> deleted;
  bool has_server_messages = false;

  Dialog *get_dialog(DialogId) { return &dialog; }
  MessagesManager *actor_id(MessagesManager *self) { return self; }
  void add(MessageId id) {
    auto message = std::make_unique<Message>();
    message->message_id = id;
    if (id.is_scheduled_server()) {
      dialog.scheduled_messages->scheduled_message_date_[id.get_scheduled_server_message_id()] = id.date;
    }
    dialog.scheduled_messages->scheduled_messages_[id] = std::move(message);
  }
  unique_ptr<Message> do_delete_scheduled_message(Dialog *d, MessageId id, bool, const char *) {
    auto it = d->scheduled_messages->scheduled_messages_.find(id);
    if (it == d->scheduled_messages->scheduled_messages_.end()) return nullptr;
    auto result = std::move(it->second);
    d->scheduled_messages->scheduled_messages_.erase(it);
    d->scheduled_messages->scheduled_message_date_.erase(id.get_scheduled_server_message_id());
    return result;
  }
  MessageFullId on_get_message(DialogId, tl_object_ptr<telegram_api::Message> message, bool, bool, const char *) {
    for (auto &it : dialog.scheduled_messages->scheduled_messages_) {
      if (it.first.server == message->id.server) {
        auto old_id = it.first;
        do_delete_scheduled_message(&dialog, old_id, false, "");
        break;
      }
    }
    add(message->id);
    return {message->id};
  }
  void on_update_dialog_has_scheduled_server_messages(DialogId, bool value) { has_server_messages = value; }
  void send_update_delete_messages(DialogId, vector<int64> &&ids, bool) {
    deleted.insert(deleted.end(), ids.begin(), ids.end());
  }
  void send_update_chat_has_scheduled_messages(Dialog *, bool) {}
  void on_get_scheduled_messages_from_database(DialogId, vector<MessageDbDialogMessage> &&) {}

  void on_get_scheduled_server_messages(DialogId dialog_id, uint32 generation,
                                        vector<tl_object_ptr<telegram_api::Message>> &&messages, bool is_not_modified,
                                        const vector<ScheduledServerMessageId> &known_server_message_ids);
  void load_dialog_scheduled_messages(DialogId dialog_id, bool from_database, int64 hash, Promise<Unit> &&promise);

  void request() { load_dialog_scheduled_messages({}, false, 0, {}); }
  void answer(vector<MessageId> ids) {
    vector<tl_object_ptr<telegram_api::Message>> messages;
    for (auto id : ids) {
      messages.push_back(std::make_unique<telegram_api::Message>());
      messages.back()->id = id;
    }
    on_get_scheduled_server_messages({}, td.query->generation, std::move(messages), false, td.query->known);
  }
  void sent(MessageId unsent, MessageId id) {
    do_delete_scheduled_message(&dialog, unsent, false, "");
    add(id);
  }
  size_t count() const { return dialog.scheduled_messages->scheduled_messages_.size(); }
};

/* PRODUCTION_METHODS */

int main() {
  const MessageId unsent{0, 100}, first{1, 100}, second{2, 200};
  {  // The server answers before it stores the new message, but the answer comes after the message was sent.
    MessagesManager m;
    m.add(unsent);
    m.request();
    m.sent(unsent, first);
    m.answer({});
    if (m.count() != 1 || !m.deleted.empty() || !m.has_server_messages) {
      std::cerr << "just scheduled message lost\n";
      return 1;
    }
  }
  {  // The same with an older message, which the server still has.
    MessagesManager m;
    m.add(second);
    m.add(unsent);
    m.request();
    m.sent(unsent, first);
    m.answer({second});
    CHECK(m.count() == 2 && m.deleted.empty() && m.has_server_messages);
  }
  {  // Messages known before the request and missing in the answer are still deleted.
    MessagesManager m;
    m.add(first);
    m.add(second);
    m.request();
    m.answer({second});
    CHECK(m.count() == 1 && m.deleted == vector<int64>{first.get()} && m.has_server_messages);
    m.request();
    m.answer({});
    CHECK(m.count() == 0 && m.deleted.size() == 2 && !m.has_server_messages);
  }
  {  // A changed date gives the message a new identifier, but it is the same message for the server.
    MessagesManager m;
    m.add(first);
    m.request();
    m.answer({MessageId{1, 300}});
    CHECK(m.count() == 1 && m.deleted.empty() && m.has_server_messages);
  }
  {  // Yet unsent messages are never part of an answer.
    MessagesManager m;
    m.add(unsent);
    m.request();
    m.answer({});
    CHECK(m.count() == 1 && m.deleted.empty() && !m.has_server_messages);
  }
  std::cout << "ok\n";
}
