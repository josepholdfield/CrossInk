"""Run sleep entry and bitmap rendering with display doubles, not a physical panel."""

import os
from pathlib import Path
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def definition(source, signature):
    start = source.index(signature)
    end = source.index("{", start) + 1
    depth = 1
    while depth:
        depth += (source[end] == "{") - (source[end] == "}")
        end += 1
    return source[start:end]


HARNESS = r"""
#include <cassert>
#include <cmath>
#include <cstdint>
#include <memory>
#include <new>
#include <string>
#include <string_view>
#include <vector>

template <typename... Args>
void ignoreLog(Args&&...) {}
#define LOG_DBG(...) ignoreLog(__VA_ARGS__)
#define LOG_ERR(...) ignoreLog(__VA_ARGS__)
#define LOG_INF(...) ignoreLog(__VA_ARGS__)
constexpr bool TURN_OFF_SCREEN_AFTER_SLEEP_REFRESH = true;
constexpr int Logo120 = 0, UI_10_FONT_ID = 0, SMALL_FONT_ID = 0, STR_CROSSINK = 0, STR_SLEEPING = 0;
const char* tr(int) { return ""; }
enum class EpdFontFamily { BOLD };

std::vector<std::string_view> events;
bool inverted, x3, gray, rebuildSucceeds = true;
enum class Input { Missing, Valid, Corrupt };
Input coverFile = Input::Missing, overlayPng = Input::Missing;
struct { void setInverted(bool value) { inverted = value; } } display;
struct { bool deviceIsX3() const { return x3; } } gpio;
struct { std::string openEpubPath; bool lastSleepFromReader = true; } APP_STATE{"book.xtc"};
struct { void ensureLoaded() {} } RECENT_BOOKS;
namespace BookStatsTracking { bool isEnabled(const std::string&) { return true; } }
std::string bookStatsCachePathFor(const std::string&) { return {}; }

struct CrossPointSettings {
  enum SLEEP_SCREEN_MODE {
    DARK, LIGHT, CUSTOM, COVER, BLANK, COVER_CUSTOM, OVERLAY, READING_STATS_SLEEP,
    MINIMAL_SLEEP, QUICK_RESUME, MINIMAL_STATS_SLEEP, DASHBOARD_SLEEP, COVER_OVERLAY
  };
  enum SLEEP_SCREEN_COVER_MODE { FIT, CROP };
  enum SLEEP_SCREEN_COVER_FILTER { NO_FILTER };
  SLEEP_SCREEN_MODE sleepScreen;
  int sleepScreenCoverMode = FIT, sleepScreenCoverFilter = NO_FILTER, screenInverted = 1;
  bool usesQuickResumeSleep(bool timeout) const { return sleepScreen == QUICK_RESUME || timeout; }
  int getReaderFontId() const { return 0; }
} SETTINGS;

struct Bitmap;
enum class Frame { Page, White, Bitmap, Default };
struct HalDisplay { enum RefreshMode { FULL_REFRESH, HALF_REFRESH }; };
struct GfxRenderer {
  enum class Orientation { Portrait };
  static constexpr auto Portrait = Orientation::Portrait;
  enum RenderMode { BW, GRAYSCALE_LSB, GRAYSCALE_MSB } mode = BW;
  mutable Frame frame = Frame::Page;
  void setOrientation(Orientation) {}
  Orientation getOrientation() const { return Portrait; }
  RenderMode getRenderMode() const { return mode; }
  int getScreenWidth() const { return 480; }
  int getScreenHeight() const { return 800; }
  void clearScreen() const { frame = Frame::White; }
  void drawImage(int, int, int, int, int) const { frame = Frame::Default; }
  void drawCenteredText(int, int, const char*, bool = true, EpdFontFamily = EpdFontFamily::BOLD) const {}
  void invertScreen() const {}
  bool drawBitmap(Bitmap&, int, int, int, int, float, float, bool = false) const {
    assert(false);  // Only cover BMPs and PNG overlays are supplied by these fixtures.
    return false;
  }
  void displayBuffer(HalDisplay::RefreshMode refresh, bool turnOff = false) const {
    assert(mode == BW);
    assert(!inverted || (SETTINGS.sleepScreen == CrossPointSettings::OVERLAY && frame == Frame::Page));
    if (refresh == HalDisplay::FULL_REFRESH) {
      assert(!inverted && frame == Frame::White && !turnOff);
      events.push_back("white full");
    } else {
      assert(turnOff);
      switch (frame) {
        case Frame::Page: events.push_back("page half off"); break;
        case Frame::White: events.push_back("white half off"); break;
        case Frame::Bitmap: events.push_back("bitmap half off"); break;
        case Frame::Default: events.push_back("default half off"); break;
      }
    }
  }
  bool supportsAbsoluteGrayscale() const { return true; }
  bool supportsDirectGrayscale() const { return true; }
  bool displayDirectGrayscaleBase() const {
    assert(!inverted && mode == BW);
    events.push_back("direct base");
    return true;
  }
  bool displayAbsoluteGrayscaleBase() const { assert(false); return false; }
  void displayGrayscaleBase(HalDisplay::RefreshMode) const { assert(false); }
  void setRenderMode(RenderMode next) { mode = next; }
  void copyGrayscaleLsbBuffers() const { assert(mode == GRAYSCALE_LSB); events.push_back("LSB"); }
  void copyGrayscaleMsbBuffers() const { assert(mode == GRAYSCALE_MSB); events.push_back("MSB"); }
  void displayGrayBuffer(bool turnOff) const {
    assert(!inverted && mode == GRAYSCALE_MSB && turnOff);
    events.push_back("gray off");
  }
  bool releaseSdCardFontForLowMemory(int) const { return false; }
  bool storeBwBuffer() const { assert(false); return false; }
  void restoreBwBuffer() const { assert(false); }
};

struct FsFile { void close() {} };
struct {
  bool openFileForRead(const char*, const std::string& path, FsFile&) {
    return path == "cover.bmp" && coverFile != Input::Missing;
  }
  bool exists(std::string_view path) { return path == "/sleep.png" && overlayPng != Input::Missing; }
} Storage;
enum class BmpReaderError { Ok, Invalid };
struct Bitmap {
  Bitmap(FsFile&, bool = false, int = 0) {}
  bool hasGreyscale() const { return gray; }
  BmpReaderError parseHeaders() const { return coverFile == Input::Corrupt ? BmpReaderError::Invalid : BmpReaderError::Ok; }
  BmpReaderError rewindToData() const { return BmpReaderError::Ok; }
  static const char* errorToString(BmpReaderError) { return "invalid"; }
  int getWidth() const { return 100; }
  int getHeight() const { return 100; }
};
int imageToneProfile(bool) { return 0; }
int bookCoverToneProfile(const GfxRenderer&) { return 0; }
struct ImageToneProfile { static constexpr int Legacy = 0; };
namespace SleepCoverAssets {
std::string cachedCoverPathFor(const std::string&, bool, int, bool*) {
  return coverFile != Input::Missing ? "cover.bmp" : "";
}
bool prepareFullCoverForPath(const std::string&, bool, GfxRenderer*, int) { return false; }
}
namespace FsHelpers {
bool checkFileExtension(const std::string& path, std::string_view ext) { return path.ends_with(ext); }
}
struct XtcReaderActivity {
  static bool drawCurrentPageToBuffer(const std::string&, GfxRenderer& renderer) {
    events.push_back("rebuild page");
    renderer.frame = rebuildSucceeds ? Frame::Page : Frame::Bitmap;
    return rebuildSucceeds;
  }
};
using TxtReaderActivity = XtcReaderActivity;
using EpubReaderActivity = XtcReaderActivity;
void hideOverlayBatteryStrip(const GfxRenderer& renderer) { assert(renderer.frame == Frame::Page); }
struct {
  uint32_t getFreeHeap() const { return 100 * 1024; }
  uint32_t getMaxAllocHeap() const { return getFreeHeap(); }
} ESP;
struct PngOverlayCtx;
constexpr auto pngSleepOpen = nullptr, pngSleepClose = nullptr, pngSleepRead = nullptr,
               pngSleepSeek = nullptr, pngOverlayDraw = nullptr;
constexpr int PNG_SUCCESS = 0;
struct PNG {
  int open(std::string_view path, auto...) { assert(path == "/sleep.png"); return PNG_SUCCESS; }
  void close() {}
  int getWidth() const { return 100; }
  int getHeight() const { return 100; }
  int decode(PngOverlayCtx* ctx, int);
};
namespace ImageFolderIndex {
void recordSleepAttempt(int, bool) {}
}
enum class SleepImageMode : uint8_t;
struct SleepImageSelection {
  std::string path;
  bool isPng = false;
  int rotation = 0;
};
bool selectPinnedSleepImage(SleepImageMode, SleepImageSelection&) { return false; }
bool selectRandomSleepImage(SleepImageMode, SleepImageSelection&, bool = false, bool = false) { return false; }

struct Activity {
  GfxRenderer& renderer;
  explicit Activity(GfxRenderer& renderer) : renderer(renderer) {}
  void onEnter() {}
};
struct SleepActivity : Activity {
  using Activity::Activity;
  mutable bool monochromeFrame = false;
  bool fromTimeout = false, sleepPopupShown = false;
  bool canSnapshotOverlayBackground = false, overlayBackgroundAvailable = false;
  std::string currentBookPath;
  void onEnter();
  void showSleepPopup() { events.push_back("popup"); }
  void renderLastScreenSleepScreen() const { events.push_back("quick resume"); }
  void renderOverlaySleepScreen(Bitmap* cover = nullptr) const;
  void renderCustomSleepScreen() const {
    FsFile file;
    Bitmap bitmap(file, false, 0);
    assert(renderBitmapSleepScreen(bitmap));
  }
  void renderCoverSleepScreen() const;
  void renderDefaultSleepScreen() const;
  void renderBlankSleepScreen() const;
  void renderMinimalSleepScreen() const { assert(false); }
  void renderMinimalStatsSleepScreen() const { assert(false); }
  void renderReadingStatsSleepScreen() const { assert(false); }
  void renderDashboardSleepScreen() const { assert(false); }
  struct BitmapPlacement {};
  BitmapPlacement prepareSleepBitmap(Bitmap&) const { return {}; }
  bool drawSleepBitmap(Bitmap&, const BitmapPlacement&) const {
    renderer.frame = Frame::Bitmap;
    return true;
  }
  bool renderBitmapSleepScreen(Bitmap&) const;
};
"""

CHECKS = r"""
using Settings = CrossPointSettings;
using Events = std::vector<std::string_view>;

// Exercise the real compositing and fallback control flow without decoding a fixture image.
int PNG::decode(PngOverlayCtx* ctx, int) {
  if (ctx->renderer->mode == GfxRenderer::BW) {
    switch (ctx->renderer->frame) {
      case Frame::Page: events.push_back("PNG on page"); break;
      case Frame::White: events.push_back("PNG on white"); break;
      case Frame::Bitmap: events.push_back("PNG on cover"); break;
      case Frame::Default: assert(false); break;
    }
  }
  return overlayPng == Input::Corrupt ? 1 : PNG_SUCCESS;
}

bool run(Settings::SLEEP_SCREEN_MODE mode, bool readerPage = false, bool timeout = false,
         bool popupAlreadyShown = false) {
  events.clear();
  inverted = true;  // Begin on a Night Mode reader page.
  SETTINGS.sleepScreen = mode;
  GfxRenderer renderer;
  SleepActivity sleep(renderer);
  sleep.canSnapshotOverlayBackground = readerPage;
  sleep.fromTimeout = timeout;
  sleep.sleepPopupShown = popupAlreadyShown;
  sleep.onEnter();
  assert(renderer.mode == GfxRenderer::BW);
  return sleep.monochromeFrame;
}

int main() {
  x3 = true;
  assert(run(Settings::CUSTOM));
  assert((events == Events{"popup", "white full", "bitmap half off"}));
  assert(run(Settings::BLANK));
  assert(!inverted && (events == Events{"popup", "white half off"}));
  x3 = false;
  assert(run(Settings::CUSTOM));
  assert((events == Events{"popup", "bitmap half off"}));

  x3 = gray = true;
  assert(!run(Settings::CUSTOM, false, false, true));
  assert((events == Events{"white full", "direct base", "LSB", "MSB", "gray off"}));

  run(Settings::QUICK_RESUME);
  assert(inverted && (events == Events{"quick resume"}));
  run(Settings::CUSTOM, true, true);
  assert(inverted && (events == Events{"quick resume"}));
  run(Settings::OVERLAY, true);
  assert(inverted && (events == Events{"popup", "rebuild page", "page half off"}));

  // The same missing cover with a readable book path can fall back to either a
  // white background (e.g. Home) or an actual rebuilt reader page.
  overlayPng = Input::Valid;
  assert(!run(Settings::COVER_OVERLAY));
  const Events whitePng{"popup", "white full", "PNG on white", "direct base", "LSB", "MSB", "gray off"};
  assert(!inverted && events == whitePng);
  assert(!run(Settings::COVER_OVERLAY, true));
  assert(!inverted &&
         (events == Events{"popup", "rebuild page", "PNG on page", "direct base", "LSB", "MSB", "gray off"}));

  rebuildSucceeds = false;
  assert(!run(Settings::COVER_OVERLAY, true));
  assert((events == Events{"popup", "rebuild page", "white full", "PNG on white", "direct base", "LSB", "MSB",
                           "gray off"}));
  rebuildSucceeds = true;

  coverFile = Input::Corrupt;
  assert(!run(Settings::COVER_OVERLAY));
  assert(events == whitePng);

  coverFile = Input::Valid;
  assert(!run(Settings::COVER_OVERLAY));
  assert((events == Events{"popup", "white full", "PNG on cover", "direct base", "LSB", "MSB", "gray off"}));
  overlayPng = Input::Missing;
  assert(!run(Settings::COVER_OVERLAY));
  assert((events == Events{"popup", "white full", "direct base", "LSB", "MSB", "gray off"}));

  coverFile = Input::Missing;
  assert(run(Settings::COVER_OVERLAY));
  assert((events == Events{"popup", "white full", "default half off"}));
  assert(!run(Settings::COVER_OVERLAY, true));
  assert((events == Events{"popup", "rebuild page", "page half off"}));

  overlayPng = Input::Corrupt;
  assert(run(Settings::COVER_OVERLAY));
  assert((events == Events{"popup", "white full", "PNG on white", "default half off"}));
  assert(run(Settings::COVER_OVERLAY, true));
  assert((events == Events{"popup", "rebuild page", "PNG on page", "white full", "default half off"}));

  x3 = false;
  assert(run(Settings::COVER_OVERLAY, true));
  assert((events == Events{"popup", "rebuild page", "PNG on page", "default half off"}));

  overlayPng = Input::Valid;
  assert(!run(Settings::COVER_OVERLAY));
  assert((events == Events{"popup", "PNG on white", "direct base", "LSB", "MSB", "gray off"}));
}
"""


def main():
    source = (ROOT / "src/activities/boot_sleep/SleepActivity.cpp").read_text()
    types = ("struct PngOverlayCtx", "enum class OverlayDrawResult", "enum class SleepImageMode")
    functions = (
        "bool cleanPanelBeforeSleepScreen(",
        "void SleepActivity::onEnter()",
        "void SleepActivity::renderDefaultSleepScreen()",
        "bool SleepActivity::renderBitmapSleepScreen(",
        "void SleepActivity::renderCoverSleepScreen()",
        "void SleepActivity::renderBlankSleepScreen()",
        "void SleepActivity::renderOverlaySleepScreen(",
    )
    production = "\n".join(
        [definition(source, signature) + ";" for signature in types]
        + [definition(source, signature) for signature in functions]
    )
    with tempfile.TemporaryDirectory(prefix="crossink-sleep-cleanup-") as directory:
        cpp = Path(directory) / "test.cpp"
        exe = Path(directory) / "test"
        cpp.write_text(HARNESS + production + CHECKS)
        subprocess.run(
            [os.environ.get("CXX", "c++"), "-std=c++20", "-Wall", "-Wextra", "-Werror", str(cpp), "-o", str(exe)],
            check=True,
        )
        subprocess.run([str(exe)], check=True)
    print("PASS: X3 white refresh ordering, Cover Overlay fallbacks, retained pages, and single-refresh Blank")


if __name__ == "__main__":
    main()
