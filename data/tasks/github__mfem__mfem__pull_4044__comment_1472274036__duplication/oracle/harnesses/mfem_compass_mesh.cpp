#include "mfem.hpp"

#include <iostream>

int main()
{
   mfem::Mesh mesh("data/compass.mesh", 1, 1, true);

   const auto names = mesh.attribute_sets.GetAttributeSetNames();
   if (mesh.Dimension() != 2 || mesh.GetNE() != 12 || mesh.GetNBE() != 8)
   {
      return 1;
   }
   if (names.size() != 16 || names.count("Rose") != 1 ||
       mesh.attribute_sets.GetAttributeSet("Rose").Size() != 8)
   {
      return 1;
   }

   std::cout << "MFEM compass mesh loaded 12 elements, 8 boundary elements, "
                "and 16 named element sets\n";
   return 0;
}
