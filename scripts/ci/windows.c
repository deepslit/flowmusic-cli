// Forward the original UTF-16 argument tail and stdio without a shell.
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <wchar.h>
#include <stdio.h>

static wchar_t python[32768], line[32768];

static BOOL WINAPI parent_ctrl(DWORD event) {
    // Python in our console receives Ctrl+C and handles its own cleanup.
    return event == CTRL_C_EVENT || event == CTRL_BREAK_EVENT;
}

int wmain(void) {
    DWORD n = GetModuleFileNameW(NULL, python, 32768);
    if (!n || n >= 32768) return 1;
    wchar_t *file = wcsrchr(python, L'\\');
    if (!file || file - python + 21 >= 32768) return 1;
    wcscpy(file, L"\\runtime\\python.exe");

    const wchar_t *args = GetCommandLineW();
    int quoted = 0;
    while (*args && (quoted || (*args != L' ' && *args != L'\t'))) {
        if (*args == L'"') quoted = !quoted;
        ++args;
    }
    const wchar_t *fmt = L"\"%ls\" -X utf8 -I -B -m flowmusic_cli%ls";
    if (wcslen(python) + wcslen(args) + wcslen(fmt) >= 32768) return 1;
    if (swprintf(line, 32768, fmt, python, args) < 0) return 1;
    STARTUPINFOW si = {0};
    PROCESS_INFORMATION pi = {0};
    si.cb = sizeof(si);
    SetConsoleCtrlHandler(parent_ctrl, TRUE);
    if (!CreateProcessW(python, line, NULL, NULL, TRUE, 0, NULL, NULL, &si, &pi)) {
        fwprintf(stderr, L"Cannot start runtime\\python.exe (Windows error %lu).\n", GetLastError());
        return 1;
    }
    CloseHandle(pi.hThread);
    DWORD code = 1;
    WaitForSingleObject(pi.hProcess, INFINITE);
    GetExitCodeProcess(pi.hProcess, &code);
    CloseHandle(pi.hProcess);
    return (int)code;
}
