// Public-API behavior harness for solidity libevmasm Assembly::assembleLegacy().
// Drives the real Assembly public API (append + assemble) and prints the
// observable legacy bytecode as hex. The bytecode is preserved across the
// instruction-offset bookkeeping refactor in PR 15368, so the same output is
// produced at both the start and golden commits.
#include <libevmasm/Assembly.h>
#include <libevmasm/Instruction.h>
#include <libevmasm/LinkerObject.h>
#include <liblangutil/EVMVersion.h>

#include <iostream>
#include <optional>

int main()
{
	using namespace solidity;
	using namespace solidity::evmasm;

	langutil::EVMVersion const evmVersion;
	Assembly assembly{evmVersion, /*_creation=*/false, /*_eofVersion=*/std::nullopt, /*_name=*/{}};

	// A small but non-trivial legacy program that forces assembleLegacy() to walk
	// several AssemblyItem kinds (pushes, operations, a tag and a jump).
	auto tag = assembly.newTag();
	assembly.append(tag);
	assembly.append(u256(1));
	assembly.append(u256(2));
	assembly.append(Instruction::ADD);
	assembly.append(Instruction::DUP1);
	assembly.appendJump(tag);
	assembly.append(Instruction::STOP);

	LinkerObject const& object = assembly.assemble();
	std::cout << object.toHex() << "\n";
	return 0;
}
