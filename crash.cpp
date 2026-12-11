// Small test to see how MSVC names things defined inside a function
// (local structs and lambdas), and how those names end up in the PDB.
#include <cstdio>

struct URGIHandler {
    __declspec(noinline) void SwitchText(int v) {
        // local struct inside a member function
        struct Local {
            void Run(int x) { std::printf("local %d\n", x); }
        };
        Local{}.Run(v);

        // generic lambda inside a member function
        auto generic = [](auto x) { std::printf("generic %d\n", (int)x); };
        generic(v);
    }
};

int main(int argc, char**) {
    URGIHandler{}.SwitchText(argc);
    return 0;
}
