// Runs TDLib's production ResourceManager and ResourceState with doubles for the actors, the clock and the network.
// Compiled as "doubles.h" for the production sources and, with FILE_SPEED_MAIN, as the test itself.
#pragma once
#include <algorithm>
#include <cstdint>
#include <cstdlib>
#include <functional>
#include <iostream>
#include <map>
#include <memory>
#include <queue>
#include <string>
#include <utility>
#include <vector>

namespace td {
using int8 = int8_t;
using int32 = int32_t;
using int64 = int64_t;
using uint64 = uint64_t;
using std::string;
using std::vector;
template <class T> using unique_ptr = std::unique_ptr<T>;
using std::make_unique;
using std::max;
using std::min;
template <class T> T clamp(T value, T low, T high) { return min(max(value, low), high); }
template <class T, class F> T narrow_cast(F value) { return static_cast<T>(value); }

struct StringBuilder {};
template <class T> StringBuilder &operator<<(StringBuilder &sb, const T &) { return sb; }
struct Sink { template <class T> Sink &operator<<(const T &) { return *this; } };
template <class T> int tag(const char *, const T &) { return 0; }
[[noreturn]] inline void fail(const string &what) { std::cerr << what << std::endl; std::exit(1); }
#define LOG(...) ::td::Sink {}
#define VLOG(...) ::td::Sink {}
#define CHECK(x) do { if (!(x)) ::td::fail("CHECK failed: " #x); } while (false)

template <class F> struct ScopeGuard { F f; ~ScopeGuard() { f(); } };
struct ScopeGuardMaker { template <class F> ScopeGuard<F> operator+(F f) { return {std::move(f)}; } };
#define SCOPE_EXIT auto scope_guard = ::td::ScopeGuardMaker{} + [&]

struct Time { static double t; static double now() { return t; } };

struct HeapNode { bool is_in = false; bool in_heap() const { return is_in; } };
template <class K> class KHeap {
  vector<std::pair<K, HeapNode *>> v_;
  auto find(HeapNode *node) { return std::find_if(v_.begin(), v_.end(), [&](auto &x) { return x.second == node; }); }
 public:
  bool empty() const { return v_.empty(); }
  void insert(K key, HeapNode *node) { CHECK(!node->is_in); node->is_in = true; v_.emplace_back(key, node); }
  void fix(K key, HeapNode *node) { find(node)->first = key; }
  void erase(HeapNode *node) { v_.erase(find(node)); node->is_in = false; }
  HeapNode *pop() {
    auto it = std::min_element(v_.begin(), v_.end(), [](auto &a, auto &b) { return a.first < b.first; });
    auto *node = it->second;
    erase(node);
    return node;
  }
};
template <class T> class Container {
  std::map<uint64, T> v_;
  uint64 last_ = 0;
 public:
  uint64 create() { v_[++last_]; return last_; }
  T *get(uint64 id) { auto it = v_.find(id); return it == v_.end() ? nullptr : &it->second; }
  void erase(uint64 id) { v_.erase(id); }
  bool empty() const { return v_.empty(); }
};

// Closures run later, one after another, as in the scheduler
inline std::queue<std::function<void()>> &closures() { static std::queue<std::function<void()>> q; return q; }
inline void run_closures() {
  while (!closures().empty()) {
    auto f = std::move(closures().front());
    closures().pop();
    f();
  }
}
class Actor {
 public:
  uint64 token_ = 0;
  virtual ~Actor() = default;
  virtual void hangup() {}
  virtual void hangup_shared() {}
  virtual void loop() {}
  void stop() {}
  uint64 get_link_token() const { return token_; }
};
template <class T = Actor> struct ActorShared {
  T *actor = nullptr;
  uint64 token = 0;
};
template <class T> ActorShared<T> actor_shared(T *actor, uint64 token) { return {actor, token}; }
template <class T, class F, class... Args> void send_closure(const ActorShared<T> &to, F f, Args... args) {
  closures().push([to, f, args...] {
    to.actor->token_ = to.token;
    (to.actor->*f)(args...);
  });
}
class ResourceManager;
class ResourceState;
class FileLoaderActor : public Actor {
 public:
  virtual void set_resource_manager(ActorShared<ResourceManager> manager) = 0;
  virtual void update_priority(int8 priority) = 0;
  virtual void update_resources(const ResourceState &other) = 0;
};
}  // namespace td

#ifdef FILE_SPEED_MAIN
#include "td/telegram/files/ResourceManager.h"
#include "td/telegram/files/ResourceState.h"

double td::Time::t = 100;

namespace td {
static bool is_premium;
static int64 session_count_option;
struct Global {
  bool get_option_boolean(const string &name) const { CHECK(name == "is_premium"); return is_premium; }
  int64 get_option_integer(const string &name) const { CHECK(name == "session_count"); return session_count_option; }
};
static Global *G() { static Global global; return &global; }

struct NetQueryDispatcher {
  static int32 get_session_count() { return max(static_cast<int32>(G()->get_option_integer("session_count")), 1); }
  static int32 get_upload_session_count(int32 raw_dc_id);
  static int32 get_download_session_count();
};
/* PRODUCTION_SESSION_COUNTS */

static constexpr int64 MB = 1 << 20;
struct FileDownloadManager {
  bool stop_flag_ = false;
  int64 min_download_resource_limit_ = 0, max_download_resource_limit_ = 0;
  std::map<int, ActorShared<ResourceManager>> download_resource_manager_map_, download_small_resource_manager_map_;
  void update_resource_limits();
};
struct FileUploadManager {
  bool stop_flag_ = false;
  ActorShared<ResourceManager> upload_resource_manager_;
  void update_resource_limits();
};
/* PRODUCTION_LIMITS */

static int32 choose_part_size(int64 size_, int64 limit_) {
  int32 part_size = 0;
  /* PRODUCTION_PART_SIZE */
  return part_size;
}

// Transfers one endless file as FileDownloader and FileUploader do, through a link with a given speed and round trip
struct Loader final : public FileLoaderActor {
  ActorShared<ResourceManager> manager;
  ResourceState state;
  int64 part_size = 0;
  double rate = 0, round_trip = 0, link_free = 0;
  std::queue<double> done_at;  // the link is a queue, so parts finish in the order they were sent
  int64 in_flight = 0, max_in_flight = 0, total = 0;

  void set_resource_manager(ActorShared<ResourceManager> new_manager) final {
    manager = new_manager;
    request();
  }
  void update_priority(int8) final {}
  void update_resources(const ResourceState &other) final {
    state.update_slave(other);
    while (state.unused() >= part_size) {
      state.start_use(part_size);
      in_flight += part_size;
      link_free = max(Time::now() + round_trip, link_free) + static_cast<double>(part_size) / rate;
      done_at.push(link_free);
      max_in_flight = max(max_in_flight, in_flight);
    }
  }
  void request() {
    state.update_estimated_limit(1000 * MB);
    send_closure(manager, &ResourceManager::update_resources, state);
  }
  void run(double seconds) {
    auto end = Time::now() + seconds;
    run_closures();
    while (!done_at.empty() && done_at.front() <= end) {
      Time::t = done_at.front();
      done_at.pop();
      in_flight -= part_size;
      total += part_size;
      send_closure(manager, &ResourceManager::on_part_transferred, part_size);
      state.stop_use(part_size);
      request();
      run_closures();
    }
    Time::t = end;
  }
};

static void check(bool ok, const string &what) { if (!ok) fail(what); }

struct Transfer {
  FileDownloadManager downloads;
  FileUploadManager uploads;
  unique_ptr<ResourceManager> manager;
  Loader loader;
  Transfer(bool is_upload, double rate_mb, double round_trip) {
    downloads.update_resource_limits();
    manager = make_unique<ResourceManager>(is_upload ? 4 * MB : downloads.min_download_resource_limit_,
                                           is_upload ? 4 * MB : downloads.max_download_resource_limit_,
                                           is_upload ? ResourceManager::Mode::Greedy : ResourceManager::Mode::Baseline);
    if (is_upload) {
      uploads.upload_resource_manager_ = {manager.get(), 0};
      uploads.update_resource_limits();
    } else {
      downloads.download_resource_manager_map_[1] = {manager.get(), 0};
    }
    loader.part_size = 512 << 10;
    loader.state.set_unit_size(static_cast<size_t>(loader.part_size));
    loader.rate = rate_mb * 1e6;
    loader.round_trip = round_trip;
    manager->register_worker(ActorShared<FileLoaderActor>{&loader, 1}, 1);
    run_closures();
  }
  double speed(double seconds) {
    auto before = loader.total;
    loader.run(seconds);
    return static_cast<double>(loader.total - before) / 1e6 / seconds;
  }
  int64 max_in_flight(double seconds) {
    loader.max_in_flight = 0;
    loader.run(seconds);
    return loader.max_in_flight;
  }
  void set_premium(bool value) {
    is_premium = value;
    downloads.update_resource_limits();
    if (uploads.upload_resource_manager_.actor != nullptr) {
      uploads.update_resource_limits();
    }
    run_closures();
  }
};

static void test_premium() {
  is_premium = true;
  Transfer fast(false, 100, 0.24);
  fast.speed(1);
  check(fast.speed(3) > 95, "a Premium download must fill a fast connection");
  check(fast.max_in_flight(3) == 32 * MB, "a Premium download must use the whole window and not more");
  for (double rate : {1.0, 21.0}) {  // small parts are sent at 21 MB/s at most
    Transfer slow(false, rate, 0.1);
    check(slow.max_in_flight(60) == 16 * MB, "a slow connection must not get a longer queue than before");
  }
  Transfer upload(true, 100, 0.2);
  check(upload.max_in_flight(5) == 8 * MB, "a Premium upload must use 8 MB: less is slow, more makes the server disconnect");
  check(NetQueryDispatcher::get_download_session_count() == 8, "a Premium download must use 8 connections");
  for (int32 dc = 1; dc <= 5; dc++) {
    check(NetQueryDispatcher::get_upload_session_count(dc) == 8, "a Premium upload must use 8 connections");
  }
  check(choose_part_size(500 * MB, 0) == 512 << 10, "a big Premium download must use the biggest parts");
  check(choose_part_size(10 * MB, 0) == 64 << 10, "a small file must keep small parts");
  check(choose_part_size(500 * MB, 5 * MB) == 0, "a file that is being played must keep the original part size");
  check(choose_part_size(0, 0) == 0, "a file of unknown size must keep the original part size");
}

static void test_not_premium() {
  is_premium = false;
  Transfer download(false, 100, 0.24);
  check(download.max_in_flight(5) == 2 * MB, "a download without Premium must keep the original 2 MB");
  Transfer upload(true, 100, 0.2);
  check(upload.max_in_flight(5) == 4 * MB, "an upload without Premium must keep the original 4 MB");
  check(NetQueryDispatcher::get_download_session_count() == 2, "a download without Premium must keep 2 connections");
  for (int32 dc = 1; dc <= 5; dc++) {
    check(NetQueryDispatcher::get_upload_session_count(dc) == (dc == 2 || dc == 4 ? 4 : 8),
          "an upload without Premium must keep the original connections");
  }
  check(choose_part_size(500 * MB, 0) == 0, "a download without Premium must keep the original part size");
}

static void test_status_changes() {
  for (bool is_upload : {false, true}) {
    is_premium = false;
    Transfer transfer(is_upload, 100, 0.24);
    transfer.speed(2);
    transfer.set_premium(true);
    transfer.speed(1);
    check(transfer.max_in_flight(3) == (is_upload ? 8 : 32) * MB, "Premium must work at once, without a restart");
    transfer.set_premium(false);
    transfer.speed(2);
    check(transfer.max_in_flight(3) == (is_upload ? 4 : 2) * MB, "the original limit must return without Premium");
    check(transfer.speed(1) > 1, "the transfer must go on after the limit became smaller");
  }
}
}  // namespace td

int main() {
  td::test_premium();
  td::test_not_premium();
  td::test_status_changes();
}
#endif
