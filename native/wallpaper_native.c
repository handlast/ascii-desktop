#ifndef UNICODE
#define UNICODE
#endif
#define _UNICODE
#define WIN32_LEAN_AND_MEAN
#include <windows.h>
#include <math.h>
#include <stdarg.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <wchar.h>

#include "fish_models.h"

#ifndef M_PI
#define M_PI 3.14159265358979323846
#endif

#define FISH_COUNT 20
#define DEPTH_COUNT 3
#define FRAME_MS 33
#define WINDOW_CLASS L"NativeAsciiWallpaper"
#define WINDOW_TITLE L"Ascii wallpaper (native preview)"

enum {
    DEPTH_NEAR,
    DEPTH_MID,
    DEPTH_FAR,
};

typedef struct {
    int species;
    int depth;
    float x;
    float y;
    float vx;
    float vy;
    float phase;
    int direction;
} Fish;

typedef struct {
    HWND hwnd;
    HDC dc;
    HDC buffer_dc;
    HBITMAP buffer_bitmap;
    HGDIOBJ buffer_old;
    HFONT font;
    HBRUSH black;
    int width;
    int height;
    int cell_w;
    int cell_h;
    int cols;
    int rows;
    int preview;
    uint64_t finish_tick;
    uint64_t started;
} App;

typedef struct {
    wchar_t glyph;
    COLORREF color;
    uint8_t depth;
} Cell;

static App app;
static Fish fish[FISH_COUNT];
static uint32_t random_state = 0x41C64E6D;
static Cell *cells;
static int allocated_cells;

static COLORREF shade_color(uint32_t color, unsigned alpha, float depth);

static void log_message(const wchar_t *format, ...) {
    wchar_t path[MAX_PATH];
    DWORD length = GetModuleFileNameW(NULL, path, MAX_PATH);
    if (!length || length >= MAX_PATH)
        return;
    wchar_t *slash = wcsrchr(path, L'\\');
    if (!slash)
        return;
    wcscpy(slash + 1, L"native-wallpaper.log");
    FILE *file = _wfopen(path, L"a, ccs=UTF-8");
    if (!file)
        return;
    va_list arguments;
    va_start(arguments, format);
    vfwprintf(file, format, arguments);
    va_end(arguments);
    fwprintf(file, L"\n");
    fclose(file);
}

static void ensure_grid(void) {
    int count = app.cols * app.rows;
    if (count > allocated_cells) {
        Cell *grown = (Cell *)realloc(cells, (size_t)count * sizeof(Cell));
        if (!grown) abort();
        cells = grown;
        allocated_cells = count;
    }
    memset(cells, 0, (size_t)count * sizeof(Cell));
}

static COLORREF composite_color(COLORREF background, COLORREF foreground, unsigned alpha) {
    unsigned red = (GetRValue(foreground) * alpha +
                    GetRValue(background) * (255 - alpha)) / 255;
    unsigned green = (GetGValue(foreground) * alpha +
                      GetGValue(background) * (255 - alpha)) / 255;
    unsigned blue = (GetBValue(foreground) * alpha +
                     GetBValue(background) * (255 - alpha)) / 255;
    return RGB(red, green, blue);
}

static void put_cell(int x, int y, wchar_t glyph, COLORREF color,
                     int depth, unsigned alpha) {
    if (x < 0 || y < 0 || x >= app.cols || y >= app.rows || alpha == 0)
        return;
    Cell *cell = &cells[y * app.cols + x];
    if (depth < cell->depth)
        return;
    COLORREF source = shade_color(color, alpha, 1.0f);
    if (cell->glyph && depth == cell->depth)
        source = composite_color(cell->color, source, alpha);
    cell->glyph = glyph;
    cell->color = source;
    cell->depth = (uint8_t)depth;
}

static int random_int(int low, int high) {
    random_state = random_state * 1664525u + 1013904223u;
    return low + (int)(random_state % (uint32_t)(high - low));
}

static float random_unit(void) {
    random_state = random_state * 1664525u + 1013904223u;
    return (random_state & 0x00ffffffu) / 16777215.0f;
}

static wchar_t mirror_glyph(wchar_t ch) {
    switch (ch) {
    case L'/': return L'\\';
    case L'\\': return L'/';
    case L'<': return L'>';
    case L'>': return L'<';
    case L'(': return L')';
    case L')': return L'(';
    default: return ch;
    }
}

static COLORREF shade_color(uint32_t color, unsigned alpha, float depth) {
    float factor = (alpha / 255.0f) * depth;
    unsigned red = (unsigned)((color & 0xffu) * factor);
    unsigned green = (unsigned)(((color >> 8) & 0xffu) * factor);
    unsigned blue = (unsigned)(((color >> 16) & 0xffu) * factor);
    if (red > 255) red = 255;
    if (green > 255) green = 255;
    if (blue > 255) blue = 255;
    return RGB(red, green, blue);
}

static void init_fish(void) {
    for (int index = 0; index < FISH_COUNT; ++index) {
        Fish *item = &fish[index];
        item->species = index;
        if (index == 0 || index == 1 || index == 2)
            item->depth = DEPTH_NEAR;
        else
            item->depth = (index & 1) ? DEPTH_MID : DEPTH_FAR;
        item->x = random_unit();
        item->y = 0.08f + random_unit() * 0.78f;
        item->phase = random_unit() * (float)(M_PI * 2.0);
        item->direction = (index & 1) ? 1 : -1;
        float speed = item->depth == DEPTH_NEAR ? 0.010f :
                      item->depth == DEPTH_MID ? 0.006f : 0.003f;
        item->vx = speed * item->direction;
        item->vy = item->depth == DEPTH_FAR ? (random_unit() - 0.5f) * 0.0015f :
                   (random_unit() - 0.5f) * 0.003f;
        if (item->species == 1 || item->species == 2) {
            item->vy *= 0.12f;
            item->x = item->species == 1 ? 0.28f : 0.70f;
            item->y = item->species == 1 ? 0.35f : 0.62f;
        }
    }
}

static void update_fish(float seconds) {
    for (int index = 0; index < FISH_COUNT; ++index) {
        Fish *item = &fish[index];
        item->x += item->vx * seconds;
        item->y += item->vy * seconds;
        if (item->x < -0.15f) item->x = 1.15f;
        if (item->x > 1.15f) item->x = -0.15f;
        if (item->y < -0.08f) item->vy = fabsf(item->vy);
        if (item->y > 1.08f) item->vy = -fabsf(item->vy);
        if ((random_int(0, 100000) & 0xffff) == 1)
            item->vy += (random_unit() - 0.5f) * 0.0008f;
    }
}

static void draw_background(float t) {
    static const wchar_t beam[] = L"  ..::  ";
    COLORREF beam_color = RGB(7, 31, 39);
    for (int band = 0; band < 5; ++band) {
        int center = (band * app.cols) / 5;
        for (int y = 0; y < app.rows; y += 3) {
            int sway = (int)(sinf(t * 0.18f + band * 1.7f + y * 0.09f) *
                             (1.2f + y * 0.018f));
            for (int index = 0; beam[index]; ++index)
                put_cell(center + sway + index, y, beam[index], beam_color, 0, 180);
        }
    }

    COLORREF dust = RGB(4, 19, 25);
    for (int y = 3; y < app.rows / 3; y += 4) {
        for (int x = (y * 17) % 91; x < app.cols; x += 47)
            put_cell(x, y, ((x + y) % 5) ? L'.' : L'~', dust,
                     0, ((x + y) % 5) ? 110 : 180);
    }

    static const wchar_t *coral[] = {
        L"      /\\      ",
        L"     /  \\     ",
        L"  /\\/    \\/\\  ",
        L" /  \\    /  \\ ",
        L"/    \\  /    \\",
    };
    static const COLORREF coral_colors[] = {
        RGB(107, 38, 73), RGB(128, 46, 82), RGB(91, 53, 91)
    };
    for (int coral_index = 0; coral_index < 5; ++coral_index) {
        int x = (coral_index * 53 + 14) % (app.cols + 30) - 15;
        int base_y = app.rows - 7;
        for (int row = 0; row < 5; ++row) {
            for (int column = 0; coral[row][column]; ++column) {
                if (coral[row][column] != L' ')
                    put_cell(x + column, base_y + row, coral[row][column],
                             coral_colors[coral_index % 3], 0, 210);
            }
        }
    }
}

static void draw_fish(const Fish *item, float t) {
    int model_index = item->species * DEPTH_COUNT + item->depth;
    const NativeModel *model = &native_models[model_index];
    if (!model->count || model->count >= 65535u)
        return;

    float depth_factor = item->depth == DEPTH_NEAR ? 1.0f :
                         item->depth == DEPTH_MID ? 0.88f : 0.72f;
    int span_x = app.cols + model->width;
    int span_y = app.rows + model->height;
    int origin_x = (int)(item->x * span_x) - model->width;
    int origin_y = (int)(item->y * span_y) - model->height;
    if (origin_x >= app.cols || origin_y >= app.rows ||
        origin_x + model->width <= 0 || origin_y + model->height <= 0)
        return;

    int upright = item->species == 8 || item->species == 9 ||
                  item->species == 13 || item->species == 16;
    int facing = upright ? 1 : item->direction;
    for (uint32_t index = 0; index < model->count; ++index) {
        const NativeGlyph *glyph = &native_glyphs[model->offset + index];
        int local_x = facing > 0 ? glyph->x : model->width - 1 - glyph->x;
        int local_y = glyph->y;
        float rear = 1.0f - (float)glyph->x / (float)(model->width ? model->width : 1);
        if (!upright && item->depth != DEPTH_FAR)
            local_y += (int)(sinf(t * 2.25f - glyph->x * 0.18f + item->phase)
                             * rear * rear * (item->depth == DEPTH_NEAR ? 1.5f : 0.9f));
        int ox = glyph->offset >> 4;
        int oy = glyph->offset & 15;
        int x = origin_x + local_x + (ox >= 8 ? 1 : 0);
        int y = origin_y + local_y + (oy >= 8 ? 1 : 0);
        if (x < 0 || y < 0 || x >= app.cols || y >= app.rows)
            continue;
        wchar_t text[2] = {
            facing < 0 ? mirror_glyph((wchar_t)glyph->glyph) : (wchar_t)glyph->glyph,
            0
        };
        put_cell(x, y, text[0], (COLORREF)glyph->color, item->depth + 1,
                 (unsigned)(glyph->alpha * depth_factor));
    }
}

static void present_grid(HDC dc) {
    static wchar_t line[2048];
    int origin_x = (app.width - app.cols * app.cell_w) / 2;
    int origin_y = (app.height - app.rows * app.cell_h) / 2;
    for (int y = 0; y < app.rows; ++y) {
        int x = 0;
        while (x < app.cols) {
            Cell *cell = &cells[y * app.cols + x];
            if (!cell->glyph) {
                ++x;
                continue;
            }
            int start = x;
            COLORREF color = cell->color;
            int count = 0;
            while (x < app.cols && x - start < (int)(sizeof(line) / sizeof(line[0]) - 1)) {
                cell = &cells[y * app.cols + x];
                if (!cell->glyph || cell->color != color)
                    break;
                line[count++] = cell->glyph;
                ++x;
            }
            if (!count)
                continue;
            line[count] = 0;
            SetTextColor(dc, color);
            TextOutW(dc, origin_x + start * app.cell_w,
                     origin_y + y * app.cell_h, line, count);
        }
    }
}

static void paint(HWND hwnd) {
    PAINTSTRUCT paint;
    HDC dc = BeginPaint(hwnd, &paint);
    RECT bounds;
    GetClientRect(hwnd, &bounds);
    HDC target = app.buffer_dc ? app.buffer_dc : dc;
    FillRect(target, &bounds, app.black);
    HGDIOBJ old_font = SelectObject(target, app.font);
    SetBkMode(target, TRANSPARENT);
    float t = (float)((GetTickCount64() - app.started) / 1000.0);
    ensure_grid();
    draw_background(t);
    for (int depth = 0; depth < DEPTH_COUNT; ++depth) {
        for (int index = 0; index < FISH_COUNT; ++index) {
            if (fish[index].depth == depth)
                draw_fish(&fish[index], t);
        }
    }
    present_grid(target);
    SelectObject(target, old_font);
    if (app.buffer_dc)
        BitBlt(dc, 0, 0, app.width, app.height, app.buffer_dc, 0, 0, SRCCOPY);
    EndPaint(hwnd, &paint);
}

typedef struct {
    HWND parent;
    HWND defview;
    HWND workerw;
    int raised;
} DesktopHost;

typedef struct {
    HWND result;
    HWND icons;
} EnumHost;

static BOOL CALLBACK enum_desktop(HWND hwnd, LPARAM parameter) {
    EnumHost *found = (EnumHost *)parameter;
    HWND defview = FindWindowExW(hwnd, NULL, L"SHELLDLL_DefView", NULL);
    if (defview) {
        HWND worker = FindWindowExW(NULL, hwnd, L"WorkerW", NULL);
        if (worker) {
            found->result = worker;
            found->icons = defview;
            return FALSE;
        }
    }
    return TRUE;
}

static int find_desktop_host(DesktopHost *host) {
    HWND progman = FindWindowW(L"Progman", NULL);
    if (!progman) return 0;
    DWORD_PTR result = 0;
    SendMessageTimeoutW(progman, 0x052C, 0xD, 0x1, SMTO_NORMAL, 1000, &result);
    SendMessageTimeoutW(progman, 0x052C, 0, 0, SMTO_NORMAL, 1000, &result);

    LONG_PTR exstyle = GetWindowLongPtrW(progman, GWL_EXSTYLE);
    if (exstyle & WS_EX_NOREDIRECTIONBITMAP) {
        HWND defview = FindWindowExW(progman, NULL, L"SHELLDLL_DefView", NULL);
        HWND worker = FindWindowExW(progman, NULL, L"WorkerW", NULL);
        if (!defview) return 0;
        host->parent = progman;
        host->defview = defview;
        host->workerw = worker;
        host->raised = 1;
        return 1;
    }

    EnumHost found = {0};
    EnumWindows(enum_desktop, (LPARAM)&found);
    if (found.result) {
        host->parent = found.result;
        host->defview = found.icons;
        host->workerw = found.result;
        host->raised = 0;
        return 1;
    }
    HWND defview = FindWindowExW(progman, NULL, L"SHELLDLL_DefView", NULL);
    if (!defview) return 0;
    host->parent = progman;
    host->defview = defview;
    host->workerw = NULL;
    host->raised = 0;
    return 1;
}

static void configure_cells(HWND hwnd) {
    HDC dc = GetDC(hwnd);
    HGDIOBJ old_font = SelectObject(dc, app.font);
    SIZE size = {0};
    GetTextExtentPoint32W(dc, L"MMMMMMMMMM", 10, &size);
    app.cell_w = size.cx / 10;
    app.cell_h = size.cy;
    if (app.cell_w < 1) app.cell_w = 1;
    if (app.cell_h < 1) app.cell_h = 1;
    RECT bounds;
    GetClientRect(hwnd, &bounds);
    app.width = bounds.right;
    app.height = bounds.bottom;
    app.cols = (app.width + app.cell_w - 1) / app.cell_w;
    app.rows = (app.height + app.cell_h - 1) / app.cell_h;
    SelectObject(dc, old_font);
    if (app.buffer_dc) {
        SelectObject(app.buffer_dc, app.buffer_old);
        DeleteObject(app.buffer_bitmap);
        DeleteDC(app.buffer_dc);
    }
    app.buffer_dc = CreateCompatibleDC(dc);
    app.buffer_bitmap = CreateCompatibleBitmap(dc, app.width, app.height);
    app.buffer_old = SelectObject(app.buffer_dc, app.buffer_bitmap);
    ReleaseDC(hwnd, dc);
}

static LRESULT CALLBACK window_proc(HWND hwnd, UINT message, WPARAM wparam, LPARAM lparam) {
    switch (message) {
    case WM_CREATE:
        log_message(L"WM_CREATE hwnd=%p", hwnd);
        app.hwnd = hwnd;
        configure_cells(hwnd);
        SetTimer(hwnd, 1, FRAME_MS, NULL);
        return 0;
    case WM_SIZE:
        configure_cells(hwnd);
        return 0;
    case WM_TIMER: {
        uint64_t tick = GetTickCount64();
        static uint64_t previous = 0;
        if (!previous) previous = tick;
        float seconds = (tick - previous) / 1000.0f;
        previous = tick;
        if (seconds > 0.2f) seconds = 0.2f;
        update_fish(seconds);
        InvalidateRect(hwnd, NULL, FALSE);
        if (app.finish_tick && tick >= app.finish_tick)
            DestroyWindow(hwnd);
        return 0;
    }
    case WM_ERASEBKGND:
        return 1;
    case WM_PAINT:
        paint(hwnd);
        return 0;
    case WM_KEYDOWN:
        if (wparam == VK_ESCAPE) DestroyWindow(hwnd);
        return 0;
    case WM_CLOSE:
        DestroyWindow(hwnd);
        return 0;
    case WM_DESTROY:
        KillTimer(hwnd, 1);
        if (app.buffer_dc) {
            SelectObject(app.buffer_dc, app.buffer_old);
            DeleteObject(app.buffer_bitmap);
            DeleteDC(app.buffer_dc);
            app.buffer_dc = NULL;
            app.buffer_bitmap = NULL;
        }
        PostQuitMessage(0);
        return 0;
    }
    return DefWindowProcW(hwnd, message, wparam, lparam);
}

static int parse_duration(const wchar_t *command, int *preview) {
    int duration = 0;
    if (wcsstr(command, L"--preview")) *preview = 1;
    const wchar_t *argument = wcsstr(command, L"--duration");
    if (argument) {
        argument += wcslen(L"--duration");
        while (*argument == L' ') ++argument;
        duration = _wtoi(argument);
    }
    return duration;
}

int WINAPI WinMain(HINSTANCE instance, HINSTANCE previous, LPSTR command_ansi, int show) {
    (void)previous;
    (void)show;
    wchar_t command[512] = {0};
    MultiByteToWideChar(CP_ACP, 0, command_ansi, -1, command, 511);
    int preview = 0;
    int duration = parse_duration(command, &preview);
    log_message(L"start preview=%d duration=%d command=\"%s\"",
                preview, duration, command);

    HANDLE mutex = CreateMutexW(NULL, FALSE, L"Local\\AscllDesktopWallpaper.Native");
    if (!mutex || WaitForSingleObject(mutex, 5000) != WAIT_OBJECT_0) {
        log_message(L"mutex unavailable error=%lu", GetLastError());
        return 1;
    }

    SetProcessDPIAware();
    app.black = CreateSolidBrush(RGB(7, 24, 32));
    app.font = CreateFontW(-8, 0, 0, 0, FW_NORMAL, FALSE, FALSE, FALSE,
                           DEFAULT_CHARSET, OUT_DEFAULT_PRECIS, CLIP_DEFAULT_PRECIS,
                           ANTIALIASED_QUALITY, FIXED_PITCH | FF_MODERN, L"Consolas");
    app.started = GetTickCount64();
    if (duration > 0)
        app.finish_tick = app.started + (uint64_t)duration * 1000u;

    WNDCLASSEXW window_class = {0};
    window_class.cbSize = sizeof(window_class);
    window_class.lpfnWndProc = window_proc;
    window_class.hInstance = instance;
    window_class.hCursor = LoadCursorW(NULL, IDC_ARROW);
    window_class.hbrBackground = app.black;
    window_class.lpszClassName = WINDOW_CLASS;
    if (!RegisterClassExW(&window_class))
        return 2;

    init_fish();
    HWND hwnd = NULL;
    if (preview) {
        hwnd = CreateWindowExW(WS_EX_APPWINDOW, WINDOW_CLASS, WINDOW_TITLE,
                               WS_OVERLAPPEDWINDOW | WS_VISIBLE,
                               80, 80, 1280, 760,
                               NULL, NULL, instance, NULL);
        log_message(L"preview hwnd=%p error=%lu", hwnd, GetLastError());
    } else {
        DesktopHost host;
        if (!find_desktop_host(&host)) {
            log_message(L"desktop host not found error=%lu", GetLastError());
            return 3;
        }
        log_message(L"desktop host parent=%p defview=%p worker=%p raised=%d",
                    host.parent, host.defview, host.workerw, host.raised);
        RECT monitor = {0};
        SystemParametersInfoW(SPI_GETWORKAREA, 0, &monitor, 0);
        int width = GetSystemMetrics(SM_CXSCREEN);
        int height = GetSystemMetrics(SM_CYSCREEN);
        POINT point = {0, 0};
        ScreenToClient(host.parent, &point);
        SetLastError(0);
        hwnd = CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW,
                               WINDOW_CLASS, WINDOW_TITLE,
                               WS_CHILD | WS_VISIBLE | WS_CLIPSIBLINGS,
                               point.x, point.y, width, height,
                               host.parent, NULL, instance, NULL);
        DWORD window_error = GetLastError();
        log_message(L"direct child hwnd=%p error=%lu", hwnd, window_error);
        if (!hwnd) {
            hwnd = CreateWindowExW(WS_EX_NOACTIVATE | WS_EX_TOOLWINDOW,
                                   WINDOW_CLASS, WINDOW_TITLE,
                                   WS_POPUP | WS_VISIBLE,
                                   point.x, point.y, width, height,
                                   NULL, NULL, instance, NULL);
        }
        if (hwnd) {
            DWORD parent_thread = GetWindowThreadProcessId(host.parent, NULL);
            DWORD current_thread = GetCurrentThreadId();
            int attached = parent_thread && parent_thread != current_thread &&
                           AttachThreadInput(current_thread, parent_thread, TRUE);
            if (!GetParent(hwnd)) {
                SetLastError(0);
                HWND previous_parent = SetParent(hwnd, host.parent);
                DWORD parent_error = GetLastError();
                HWND resulting_parent = GetParent(hwnd);
                log_message(L"SetParent previous=%p result=%p error=%lu",
                            previous_parent, resulting_parent, parent_error);
                DWORD_PTR style = GetWindowLongPtrW(hwnd, GWL_STYLE);
                SetWindowLongPtrW(hwnd, GWL_STYLE,
                                  (style & ~WS_POPUP) | WS_CHILD | WS_CLIPSIBLINGS);
            }
            if (attached)
                AttachThreadInput(current_thread, parent_thread, FALSE);
            SetWindowPos(hwnd, NULL, point.x, point.y, width, height,
                         SWP_NOACTIVATE | SWP_SHOWWINDOW);
        }
        log_message(L"wallpaper hwnd=%p size=%dx%d error=%lu",
                    hwnd, width, height, GetLastError());
        if (hwnd && host.raised) {
            if (host.defview)
                SetWindowPos(hwnd, host.defview, 0, 0, 0, 0,
                             SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
            if (host.workerw)
                SetWindowPos(host.workerw, HWND_BOTTOM, 0, 0, 0, 0,
                             SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE);
        }
    }
    if (!hwnd) {
        log_message(L"window creation failed");
        return 4;
    }
    if (!preview) ShowWindow(hwnd, SW_SHOWNOACTIVATE);

    MSG message;
    while (GetMessageW(&message, NULL, 0, 0) > 0) {
        TranslateMessage(&message);
        DispatchMessageW(&message);
    }
    DeleteObject(app.font);
    DeleteObject(app.black);
    ReleaseMutex(mutex);
    CloseHandle(mutex);
    return 0;
}
