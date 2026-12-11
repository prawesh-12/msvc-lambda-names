// Small test to see how MSVC names lambdas and local scopes:
// once in the PDB debug info, and once in the mangled symbol after demangling.
#include <cstdio>

struct URGIHandler {
    __declspec(noinline) void SwitchText(int v) {
        // generic lambda inside a member function (like the Unreal frame)
        auto generic = [](auto x) { std::printf("generic %d\n", (int)x); };
        generic(v);

        // plain lambda inside a member function
        auto plain = [v]() { std::printf("plain %d\n", v); };
        plain();

        // nested scope with its own lambda
        {
            auto inner = [](int y) { std::printf("inner %d\n", y); };
            inner(v + 1);
        }
    }
};

__declspec(noinline) void FreeFunction(int v) {
    auto f = [](int x) { std::printf("free %d\n", x); };
    f(v);
}

int main(int argc, char**) {
    URGIHandler{}.SwitchText(argc);
    FreeFunction(argc);
    return 0;
}
