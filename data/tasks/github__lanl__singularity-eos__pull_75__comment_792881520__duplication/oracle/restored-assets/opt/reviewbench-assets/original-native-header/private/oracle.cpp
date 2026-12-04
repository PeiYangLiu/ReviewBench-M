#include <singularity-eos/eos/eos_variant.hpp>
#include <cassert>
#include <cmath>
struct ObservableEOS {
  Real PressureFromDensityInternalEnergy(Real rho, Real sie, Real*) const { return 2.0 * rho + 3.0 * sie; }
  Real TemperatureFromDensityInternalEnergy(Real rho, Real sie, Real*) const { return 5.0 * rho + 7.0 * sie; }
  void PTofRE(Real& rho, Real& sie, Real* lambda, Real& press, Real& temp,
              Real& dpdr, Real& dpde, Real& dtdr, Real& dtde) const {
    press = PressureFromDensityInternalEnergy(rho, sie, lambda);
    temp = TemperatureFromDensityInternalEnergy(rho, sie, lambda);
    dpdr = 2.0; dpde = 3.0; dtdr = 5.0; dtde = 7.0;
  }
};
int main() {
  singularity::Variant<ObservableEOS> eos(ObservableEOS{});
  Real rho=4.0,sie=6.0,press=0,temp=0,dpdr=0,dpde=0,dtdr=0,dtde=0;
  eos.PTofRE(rho,sie,nullptr,press,temp,dpdr,dpde,dtdr,dtde);
  assert(std::abs(press-26.0)<1e-6 && std::abs(temp-62.0)<1e-6);
  assert(std::abs(dpdr-2.0)<1e-4 && std::abs(dpde-3.0)<1e-4);
  assert(std::abs(dtdr-5.0)<1e-4 && std::abs(dtde-7.0)<1e-4);
}
