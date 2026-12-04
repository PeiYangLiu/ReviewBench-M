#include <pmacc/simulationControl/Checkpointing.hpp>

#include <cstdint>
#include <iostream>

int main()
{
#ifdef PICONGPU_ORACLE_AVAILABILITY
    pmacc::simulationControl::Checkpointing<
        pmacc::simulationControl::CheckpointingAvailability::DISABLED>
#else
    pmacc::simulationControl::Checkpointing<false>
#endif
        checkpointing;

    checkpointing.addCheckpoint(37u);
    checkpointing.dump<2u>(37u);
#ifdef PICONGPU_ORACLE_AVAILABILITY
    checkpointing.startTimeBasedCheckpointing();
    checkpointing.finishTimeBasedCheckpointing();
#else
    checkpointing.doTimeBasedCheckpointing();
    checkpointing.endTimeBasedCheckpointing();
#endif

    std::uint32_t restartStep = 91u;
    auto const restart = checkpointing.checkRestart(restartStep);
#ifdef PICONGPU_ORACLE_AVAILABILITY
    auto const firstSoftRestart = checkpointing.hasSoftRestartAttemptsLeft();
    auto const secondSoftRestart = checkpointing.hasSoftRestartAttemptsLeft();
#else
    auto const firstSoftRestart = checkpointing.doSoftRestart();
    auto const secondSoftRestart = checkpointing.doSoftRestart();
#endif

    std::cout << "restart=" << restart << " step=" << restartStep
              << " state=" << static_cast<unsigned>(checkpointing.getRestartState())
              << " configured=" << checkpointing.getRestartStep()
              << " directory=" << checkpointing.getRestartDir()
              << " soft=" << firstSoftRestart << secondSoftRestart << '\n';
}
