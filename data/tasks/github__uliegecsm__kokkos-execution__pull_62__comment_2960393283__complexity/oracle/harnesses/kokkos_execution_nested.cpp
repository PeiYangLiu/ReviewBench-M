#include "kokkos-execution/execution_space.hpp"
#include "kokkos-execution/parallel_for.hpp"
#include "kokkos-execution/stdexec.hpp"

#include "Kokkos_Core.hpp"

#include <iostream>

int main(int argc, char **argv) {
  Kokkos::initialize(argc, argv);
  {
    using Exec = Kokkos::DefaultExecutionSpace;
    constexpr int size = 16;

    Exec exec;
    Kokkos::View<int *, typename Exec::memory_space> values("values", size);
    Kokkos::deep_copy(exec, values, 0);

    const Kokkos::Execution::ExecutionSpaceContext<Exec> context(exec);
    auto increment = [=](int i) { values(i) += 1; };
    auto chain = stdexec::schedule(context.get_scheduler())
               | Kokkos::Execution::parallel_for("first", Kokkos::RangePolicy<Exec>(exec, 0, size), increment)
               | Kokkos::Execution::parallel_for("second", Kokkos::RangePolicy<Exec>(exec, 0, size), increment)
               | Kokkos::Execution::parallel_for("third", Kokkos::RangePolicy<Exec>(exec, 0, size), increment);

    stdexec::sync_wait(std::move(chain));

    auto host = Kokkos::create_mirror_view_and_copy(Kokkos::HostSpace{}, values);
    int sum = 0;
    for (int i = 0; i < size; ++i) {
      sum += host(i);
    }
    std::cout << size << ' ' << sum << '\n';
  }
  Kokkos::finalize();
}
