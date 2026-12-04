#include "dd/Operations.hpp"

#include <iostream>

int main() {
  dd::Package<> package(2);
  const qc::StandardOperation operation({}, 0, 1, qc::DCX);
  const auto forward = dd::getDD(&operation, package);
  const auto inverse = dd::getInverseDD(&operation, package);
  const auto product = package.multiply(forward, inverse);

  std::cout << std::boolalpha << product.isIdentity() << ' '
            << forward.getMatrix(2).size() << '\n';
  return product.isIdentity() ? 0 : 1;
}
