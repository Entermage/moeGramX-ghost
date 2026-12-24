// Runs the writer of TDLib's file database with doubles for the actor, the clock and the storage.
#include <cstdint>
#include <iostream>
#include <map>
#include <memory>
#include <random>
#include <sstream>
#include <stdexcept>
#include <string>
#include <utility>
#include <vector>

using std::string;
using std::vector;
using uint64 = uint64_t;
template <class K, class V> using FlatHashMap = std::map<K, V>;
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
#define LOG(...) Sink{}
struct Builder {
  std::ostringstream s;
  template <class T> Builder &operator<<(const T &v) { s << v; return *this; }
  operator string() const { return s.str(); }
};
#define PSTRING() Builder{}
string to_string(uint64 v) { return std::to_string(v); }
void require(bool ok, const char *what) { if (!ok) throw std::runtime_error(what); }

struct Unit {};
template <class T = Unit> struct Promise {
  T *out = nullptr;
  void set_value(T &&v) { if (out) *out = std::move(v); }
  void set_result(T &&v) { set_value(std::move(v)); }
};
struct Status { void ensure() {} };
struct Time { static double t; static double now() { return t; } };
double Time::t = 100;

struct FileDbId {
  uint64 id = 0;
  FileDbId() = default;
  explicit FileDbId(uint64 v) : id(v) {}
  uint64 get() const { return id; }
  bool operator>(FileDbId o) const { return id > o.id; }
};
struct FileData { string value; };

struct SqliteKeyValue {
  std::map<string, string> table;
  int commits = 0;
  bool in_transaction = false;
  string get(const string &k) { auto it = table.find(k); return it == table.end() ? string() : it->second; }
  void set(const string &k, const string &v) { require(in_transaction, "write outside of a transaction"); table[k] = v; }
  void erase(const string &k) { require(in_transaction, "write outside of a transaction"); table.erase(k); }
  Status begin_write_transaction() { require(!in_transaction, "nested transaction"); in_transaction = true; return {}; }
  Status commit_transaction() { require(in_transaction, "commit without a transaction"); in_transaction = false; commits++; return {}; }
};
struct SqliteKeyValueSafe { SqliteKeyValue kv; SqliteKeyValue &get() { return kv; } };

class Actor {
 public:
  virtual ~Actor() = default;
  virtual void timeout_expired() {}
  double timeout = 0;
  bool stopped = false;
 protected:
  void set_timeout_at(double at) { timeout = at; }
  void cancel_timeout() { timeout = 0; }
  void stop() { stopped = true; }
};
int actor_id(Actor *) { return 0; }
FileData load_file_data_impl(int, SqliteKeyValue &pmc, const string &key, FileDbId) { return {pmc.get(key)}; }

/* PRODUCTION_CLASS */;

struct Fixture {
  std::shared_ptr<SqliteKeyValueSafe> safe = std::make_shared<SqliteKeyValueSafe>();
  FileDbActor actor{FileDbId(), safe};
  SqliteKeyValue &db() { return safe->kv; }
  void advance(double seconds) {
    Time::t += seconds;
    if (actor.timeout != 0 && actor.timeout <= Time::t) {
      actor.timeout = 0;
      static_cast<Actor &>(actor).timeout_expired();
    }
  }
};

// What the table holds when each change is written at once
struct Reference {
  std::map<string, string> table;
  uint64 max_id = 0;
  void id(uint64 v) { if (v > max_id) { max_id = v; table["file_id"] = std::to_string(v); } }
  void put(const string &k, const string &v) { if (!k.empty()) table[k] = v; }
  void del(const string &k) { if (!k.empty()) table.erase(k); }
};

void test_burst() {
  Fixture f;
  for (uint64 i = 1; i <= 250; i++) f.actor.store_file_data(FileDbId(i), "data" + std::to_string(i), "r" + std::to_string(i), "", "");
  require(f.db().commits == 2, "a burst must be written in groups of 100");
  require(f.actor.timeout != 0, "the rest of a burst has no timeout");
  f.advance(0.011);
  require(f.db().commits == 3, "the rest of a burst must be written once");
  require(f.db().table.size() == 501 && f.db().get("file_id") == "250" && f.db().get("r250") == "250", "burst is incomplete");
}

void test_steady_changes_are_not_delayed() {
  Fixture f;
  double first = Time::t;
  for (uint64 i = 1; f.db().commits == 0; i++) {
    require(Time::t - first < 0.02, "steady changes push the write back");
    f.actor.store_file_data(FileDbId(i), "x", "", "", "");
    f.advance(0.003);
  }
}

void test_unchanged() {
  Fixture f;
  f.actor.store_file_data(FileDbId(1), "data", "r", "l", "g");
  f.advance(0.011);
  require(f.db().commits == 1, "first write is missing");
  for (int i = 0; i < 300; i++) f.actor.store_file_data(FileDbId(1), "data", "", "", "");
  f.advance(0.011);
  require(f.db().commits == 1, "unchanged records must not be written");
  f.actor.clear_file_data(FileDbId(1), "r", "l", "g");
  f.advance(0.011);
  f.actor.clear_file_data(FileDbId(1), "r", "l", "g");
  f.advance(0.011);
  require(f.db().commits == 2 && f.db().table.size() == 1, "erased records must be erased once");
}

void test_close_and_load() {
  Fixture f;
  f.actor.store_file_data(FileDbId(7), "data", "", "", "");
  FileData loaded;
  f.actor.load_file_data("file7", Promise<FileData>{&loaded});
  require(loaded.value == "data", "a load misses changes that wait");
  f.actor.store_file_data_ref(FileDbId(8), FileDbId(7));
  auto safe = f.safe;
  f.actor.close(Promise<>());
  require(safe->kv.get("file8") == "@@7" && safe->kv.get("file_id") == "8", "changes lost on close");
  require(f.actor.stopped && f.actor.timeout == 0, "timeout left after close");
}

void test_random(unsigned seed) {
  std::mt19937 rnd(seed);
  Fixture f;
  Reference r;
  auto pick = [&](int n) { return static_cast<int>(rnd() % n); };
  auto key = [&](const char *kind) { return pick(3) ? string() : kind + std::to_string(pick(6)); };
  for (int step = 0; step < 600; step++) {
    uint64 id = 1 + pick(12), to = 1 + pick(12);
    auto name = "file" + std::to_string(id);
    auto a = key("r"), b = key("l"), c = key("g");
    switch (pick(8)) {
      case 0:
        f.actor.clear_file_data(FileDbId(id), a, b, c);
        r.id(id); r.del(name); r.del(a); r.del(b); r.del(c);
        break;
      case 1:
        f.actor.store_file_data_ref(FileDbId(id), FileDbId(to));
        r.id(id); r.put(name, "@@" + std::to_string(to));
        break;
      case 2: {
        uint64 other = 1 + pick(12), third = 1 + pick(12);
        f.actor.optimize_refs({FileDbId(id), FileDbId(other), FileDbId(third)}, FileDbId(to));
        r.put(name, "@@" + std::to_string(to)); r.put("file" + std::to_string(other), "@@" + std::to_string(to));
        break;
      }
      default: {
        auto data = "d" + std::to_string(pick(4)), value = std::to_string(id);
        f.actor.store_file_data(FileDbId(id), data, a, b, c);
        r.id(id); r.put(name, data); r.put(a, value); r.put(b, value); r.put(c, value);
      }
    }
    require(f.db().table == r.table || (f.actor.timeout != 0 && f.actor.timeout <= Time::t + 0.0101), "waiting changes without a timeout");
    if (pick(3) == 0) f.advance(pick(2) ? 0.002 : 0.02);
    if (f.actor.timeout == 0) require(f.db().table == r.table, "table differs after a write");
  }
  f.advance(0.02);
  require(f.db().table == r.table && f.db().get("file_id") == std::to_string(r.max_id), "table differs at the end");
}

int main() {
  try {
    test_burst();
    test_steady_changes_are_not_delayed();
    test_unchanged();
    test_close_and_load();
    for (unsigned seed = 1; seed <= 300; seed++) test_random(seed);
  } catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
  }
}
