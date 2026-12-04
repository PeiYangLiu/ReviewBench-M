#include <cstddef>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <iostream>

#include "snmalloc/override/malloc-extensions.h"

int main()
{
   malloc_info_v1 before{};
   malloc_info_v1 after{};
   get_malloc_info_v1(&before);

   constexpr std::size_t initial_size = 1024 * 1024;
   auto *memory = static_cast<unsigned char *>(std::malloc(initial_size));
   if (memory == nullptr)
   {
      return 1;
   }
   std::memset(memory, 0x5a, initial_size);

   memory = static_cast<unsigned char *>(
      std::realloc(memory, initial_size * 2));
   if (memory == nullptr || memory[0] != 0x5a ||
       memory[initial_size - 1] != 0x5a)
   {
      return 1;
   }

   void *aligned = nullptr;
   if (posix_memalign(&aligned, 4096, 8192) != 0 ||
       reinterpret_cast<std::uintptr_t>(aligned) % 4096 != 0)
   {
      return 1;
   }

   get_malloc_info_v1(&after);
   if (after.current_memory_usage == 0 ||
       after.peak_memory_usage < after.current_memory_usage ||
       after.peak_memory_usage < before.peak_memory_usage)
   {
      return 1;
   }

   std::free(aligned);
   std::free(memory);
   std::cout << "snmalloc malloc/realloc/alignment and public usage statistics "
                "behaved consistently\n";
   return 0;
}
