#include "ppx/knob.h"

#include <iostream>
#include <string>

int main()
{
    ppx::KnobManager manager;
    const std::string expected = "\nApplication-specific flags\n";
    if (!manager.IsEmpty() || manager.GetUsageMsg() != expected) {
        return 1;
    }

    std::cout << "BIGWHEELS_EMPTY_KNOB_MANAGER_OK\n";
    return 0;
}
