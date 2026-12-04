#include <type_traits>
struct State { int value; int step; };
struct ValueLogger {
  using Type = int;
  static int log(const State& s) { return s.value; }
  static bool should_log(const State&) { return true; }
};
struct EvenStepLogger {
  using Type = int;
  static int log(const State& s) { return s.step; }
  static bool should_log(const State& s) { return s.step % 2 == 0; }
};
namespace mio { struct LogAlways; template<class> struct LogIf; }
namespace std {
template<> struct is_base_of<mio::LogAlways, ValueLogger> : true_type {};
template<> struct is_base_of<mio::LogIf<State>, EvenStepLogger> : true_type {};
}
#include "memilio/io/history.h"
#include <cassert>
#include <tuple>
int main() {
  mio::HistoryWithMemoryWriter<ValueLogger, EvenStepLogger> history;
  history.log(State{5, 0}); history.log(State{8, 1}); history.log(State{13, 2});
  const auto& data = history.get_log();
  assert(std::get<0>(data) == std::vector<int>({5,8,13}));
  assert(std::get<1>(data) == std::vector<int>({0,2}));
}
