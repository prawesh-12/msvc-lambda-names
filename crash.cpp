// Test for https://github.com/getsentry/symbolicator/issues/1723
//
// Crashes inside a struct and a lambda that are defined inside a member
// function, and writes a minidump (crash.dmp) so it can be symbolicated.
#include <windows.h>
#include <dbghelp.h>
#include <cstdio>
#include <cstdlib>

#pragma comment(lib, "dbghelp.lib")

static LONG WINAPI WriteDump(EXCEPTION_POINTERS* info) {
    HANDLE file = CreateFileA("crash.dmp", GENERIC_WRITE, 0, nullptr, CREATE_ALWAYS,
                              FILE_ATTRIBUTE_NORMAL, nullptr);
    MINIDUMP_EXCEPTION_INFORMATION mei{GetCurrentThreadId(), info, FALSE};
    MiniDumpWriteDump(GetCurrentProcess(), GetCurrentProcessId(), file, MiniDumpNormal, &mei,
                      nullptr, nullptr);
    CloseHandle(file);
    std::printf("wrote crash.dmp\n");
    return EXCEPTION_EXECUTE_HANDLER;
}

volatile int* g_null = nullptr;
volatile int* g_null2 = nullptr;

struct URGIHandler {
    __declspec(noinline) void SwitchText(int mode) {
        // local struct inside a member function
        struct Local {
            void Run(int x) {
                std::printf("local %d\n", x);
                g_null[x + 3] = x * 7;  // crash here (mode 1)
                std::printf("local after %d\n", x);
            }
        };

        // generic lambda inside a member function
        auto generic = [](auto x) {
            std::printf("generic %d\n", (int)x);
            g_null2[x + 11] = (int)x * 13;  // crash here (mode 2)
            std::printf("generic after %d\n", (int)x);
        };

        if (mode == 1) Local{}.Run(mode);
        if (mode == 2) generic(mode);
    }
};

int main(int argc, char** argv) {
    SetUnhandledExceptionFilter(WriteDump);
    int mode = argc > 1 ? std::atoi(argv[1]) : 1;
    URGIHandler{}.SwitchText(mode);
    return 0;
}
