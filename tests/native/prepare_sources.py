# Prepares the native test build (run by PlatformIO before compiling, see [env:native] in platformio.ini): copies
# the firmware sources without the headers that tests/native/mocks replaces, and points the compiler at the copy
# and the mocks.
import os
import shutil

Import("env")  # noqa: F821 (provided by PlatformIO)

project_dir = env.subst("$PROJECT_DIR")  # noqa: F821
mocks_dir = os.path.join(project_dir, "tests", "native", "mocks")
copy_dir = os.path.join(env.subst("$BUILD_DIR"), "project_copy")  # noqa: F821
mocked = set(os.listdir(mocks_dir))

# Left in include/, a firmware header would include the real Globals.h next to it, not the mock
shutil.rmtree(copy_dir, ignore_errors=True)
os.makedirs(copy_dir)

for folder in ("include", "src"):
    for name in os.listdir(os.path.join(project_dir, folder)):
        source = os.path.join(project_dir, folder, name)

        if os.path.isfile(source) and name not in mocked:
            shutil.copy2(source, copy_dir)

# GCC searches -iquote folders for #include "..." before the -I folders (where PlatformIO puts include/ and src/)
env.Append(CCFLAGS=["-iquote", copy_dir, "-iquote", mocks_dir])  # noqa: F821
