#include "Sample.h"

#include <iostream>

int main()
{
    lmms::Sample::PlaybackState state(true, SRC_LINEAR);
    state.setFrameIndex(17);
    state.setBackwards(true);
    std::cout << state.frameIndex() << ' ' << state.varyingPitch() << ' ' << state.backwards() << '\n';
    return 0;
}
