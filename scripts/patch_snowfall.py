#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Add XeroGram's falling snowflakes to the tdesktop main window.

The snow is a mouse-transparent QWidget above every other child of the
window body: chats, the login screen, settings layers and the media preview.
Flakes are drawn with QPainter (six-armed paths, no image assets, no extra
CMake sources) and animated at 25 fps with small per-flake dirty rectangles,
so only the pixels under the snow are repainted.

Idempotent: markers are checked before every edit and every anchor must
occur exactly once. A missing anchor is a hard failure - shipping a build
without the snow is worse than stopping the pipeline.
"""

import pathlib
import sys

MARKER = "XeroSnowfall"

INCLUDES_OLD = "#include <QtGui/QWindow>\n"
INCLUDES_NEW = """#include <QtGui/QWindow>

// XeroGram: falling snowflakes (header-only, no extra CMake sources).
#include "core/xero_snow_settings.h"
#include <QtCore/QElapsedTimer>
#include <QtCore/QRect>
#include <QtCore/QTimerEvent>
#include <QtGui/QColor>
#include <QtGui/QPaintEvent>
#include <QtGui/QPainter>
#include <QtGui/QPainterPath>
#include <QtGui/QPen>
#include <QtGui/QRegion>
#include <QtGui/QResizeEvent>
#include <cmath>
#include <random>
#include <vector>
"""

SNOW_CLASS = r'''// XeroGram: a gentle snowfall over the whole window. The overlay is a plain
// QWidget child, so it needs no Q_OBJECT/moc and no CMake source entries.
namespace {

constexpr auto kXeroSnowFrameMs = 40;

QPainterPath XeroSnowflakePath() {
	auto path = QPainterPath();
	for (int i = 0; i < 6; ++i) {
		const auto angle = i * (M_PI / 3.);
		const auto ax = std::sin(angle);
		const auto ay = -std::cos(angle);
		const auto px = -ay;
		const auto py = ax;
		path.moveTo(0, 0);
		path.lineTo(ax, ay);
		for (const auto t : { 0.48, 0.72 }) {
			path.moveTo(ax * t, ay * t);
			path.lineTo(ax * t + px * 0.2, ay * t + py * 0.2);
			path.moveTo(ax * t, ay * t);
			path.lineTo(ax * t - px * 0.2, ay * t - py * 0.2);
		}
	}
	return path;
}

class XeroSnowfall final : public QWidget {
public:
	explicit XeroSnowfall(QWidget *parent)
	: QWidget(parent)
	, _path(XeroSnowflakePath()) {
		setAttribute(Qt::WA_TransparentForMouseEvents, true);
		setAttribute(Qt::WA_NoSystemBackground, true);
		setFocusPolicy(Qt::NoFocus);
		_clock.start();
		startTimer(kXeroSnowFrameMs);
	}

protected:
	void timerEvent(QTimerEvent*) override {
		const auto &settings = XeroSnowSettings::Current();
        if (isHidden() == settings.enabled) {
            setVisible(settings.enabled);
            _clock.restart();
        }
        if (!settings.enabled || (window() && window()->isMinimized())) {
			_clock.restart();
			return;
		}
		if (_dense != settings.dense) {
            XeroResetFlakes();
        }
        const auto dt = std::min(_clock.restart() / 1000., 0.08)
            * (settings.slow ? 0.55 : 1.);
		_elapsed += dt;
		auto dirty = QRegion();
		for (auto &flake : _flakes) {
			dirty += XeroFlakeRect(flake);
			flake.y += flake.speed * dt;
			flake.x += (flake.drift
				+ std::sin(_elapsed * 0.7 + flake.phase) * 12.) * dt;
			flake.angle += flake.spin * dt;
			if (flake.y - flake.size > height()) {
				flake.y = -flake.size;
			}
			if (flake.x < -flake.size) {
				flake.x = width() + flake.size;
			} else if (flake.x > width() + flake.size) {
				flake.x = -flake.size;
			}
			dirty += XeroFlakeRect(flake);
		}
		update(dirty);
	}

	void resizeEvent(QResizeEvent *e) override {
		QWidget::resizeEvent(e);
		XeroResetFlakes();
		update();
	}

	void paintEvent(QPaintEvent *e) override {
		auto p = QPainter(this);
		p.setClipRegion(e->region());
		p.setRenderHint(QPainter::Antialiasing, true);
		for (const auto &flake : _flakes) {
			if (!e->region().intersects(XeroFlakeRect(flake))) {
				continue;
			}
			p.save();
			p.translate(flake.x, flake.y);
			p.rotate(flake.angle);
			p.scale(flake.size, flake.size);
			auto pen = QPen(QColor(255, 255, 255, int(flake.alpha * 255)));
			pen.setWidthF(0.16);
			pen.setCapStyle(Qt::RoundCap);
			p.setPen(pen);
			p.drawPath(_path);
			p.restore();
		}
	}

private:
	struct Flake {
		double x = 0.;
		double y = 0.;
		double size = 8.;
		double speed = 30.;
		double drift = 0.;
		double phase = 0.;
		double angle = 0.;
		double spin = 0.;
		double alpha = .5;
	};

	static QRect XeroFlakeRect(const Flake &flake) {
		const auto radius = int(flake.size * 1.35) + 2;
		return QRect(int(flake.x) - radius, int(flake.y) - radius,
			radius * 2, radius * 2);
	}

	void XeroResetFlakes() {
		_flakes.clear();
		_dense = XeroSnowSettings::Current().dense;
        const auto count = qBound(6, (width() * height()) / (_dense ? 16000 : 38000), 76);
		auto random = std::mt19937(0x5845524Fu); // XERO
		auto uniform = std::uniform_real_distribution<double>(0., 1.);
		_flakes.reserve(count);
		for (int i = 0; i < count; ++i) {
			auto flake = Flake();
			flake.size = 6. + uniform(random) * 14.;
			flake.speed = 16. + uniform(random) * 34.;
			flake.drift = -5. + uniform(random) * 10.;
			flake.phase = uniform(random) * 2. * M_PI;
			flake.angle = uniform(random) * 360.;
			flake.spin = -22. + uniform(random) * 44.;
			flake.alpha = .28 + uniform(random) * .42;
			flake.x = uniform(random) * width();
			flake.y = uniform(random) * height();
			_flakes.push_back(flake);
		}
	}

	bool _dense = false;
	std::vector<Flake> _flakes;
	QPainterPath _path;
	QElapsedTimer _clock;
	double _elapsed = 0.;
};

} // namespace

'''

CLASS_ANCHOR = "} // namespace\n\nconst char kOptionAutoScrollInactiveChat[]"

CTOR_OLD = "\tsetAttribute(Qt::WA_OpaquePaintEvent);\n}\n\nvoid MainWindow::initHook()"
CTOR_NEW = """\tsetAttribute(Qt::WA_OpaquePaintEvent);

\t// XeroGram: snowflakes sit above all body children (chats, login, layers).
\t_snowfall = new XeroSnowfall(bodyWidget());
\t_snowfall->setGeometry(bodyWidget()->rect());
\t_snowfall->setVisible(XeroSnowSettings::Current().enabled);
\traiseSnowfall();
}

void MainWindow::initHook()"""

FIX_ORDER_DEF_OLD = "void MainWindow::fixOrder() {\n"
FIX_ORDER_DEF_NEW = """void MainWindow::raiseSnowfall() {
\tif (_snowfall) {
\t\t_snowfall->raise();
\t}
}

void MainWindow::fixOrder() {
"""

FIX_ORDER_OLD = """void MainWindow::fixOrder() {
\tif (_setupEmailLock) _setupEmailLock->raise();
\tif (_passcodeLock) _passcodeLock->raise();
\tif (_layer) _layer->raise();
\traiseMediaPreview();
}
"""
FIX_ORDER_NEW = """void MainWindow::fixOrder() {
\tif (_setupEmailLock) _setupEmailLock->raise();
\tif (_passcodeLock) _passcodeLock->raise();
\tif (_layer) _layer->raise();
\traiseMediaPreview();
\traiseSnowfall();
}
"""

MEDIA_OLD = """void MainWindow::raiseMediaPreview() {
\tif (_mediaPreview) _mediaPreview->raise();
\tif (_testingThemeWarning) _testingThemeWarning->raise();
}
"""
MEDIA_NEW = """void MainWindow::raiseMediaPreview() {
\tif (_mediaPreview) _mediaPreview->raise();
\tif (_testingThemeWarning) _testingThemeWarning->raise();
\traiseSnowfall();
}
"""

LAYER_OLD = """\tif (const auto controller = sessionController()) {
\t\tcontroller->enableGifPauseReason(Window::GifPauseReason::Layer);
\t}
}

void MainWindow::destroyLayer()"""
LAYER_NEW = """\tif (const auto controller = sessionController()) {
\t\tcontroller->enableGifPauseReason(Window::GifPauseReason::Layer);
\t}
\traiseSnowfall();
}

void MainWindow::destroyLayer()"""

WARNING_OLD = """\t\t\t_testingThemeWarning->setHiddenCallback([this] { _testingThemeWarning.destroyDelayed(); });
\t\t}
"""
WARNING_NEW = """\t\t\t_testingThemeWarning->setHiddenCallback([this] { _testingThemeWarning.destroyDelayed(); });
\t\t\traiseSnowfall();
\t\t}
"""

GEOMETRY_OLD = """\tif (_testingThemeWarning) _testingThemeWarning->setGeometry(body);

\tif (_main) _main->checkMainSectionToLayer();
"""
GEOMETRY_NEW = """\tif (_testingThemeWarning) _testingThemeWarning->setGeometry(body);

\tif (_snowfall) {
\t\t_snowfall->setGeometry(body);
\t\traiseSnowfall();
\t}
\tif (_main) _main->checkMainSectionToLayer();
"""

HEADER_METHOD_OLD = "\tvoid raiseMediaPreview();\n"
HEADER_METHOD_NEW = "\tvoid raiseMediaPreview();\n\tvoid raiseSnowfall();\n"

HEADER_MEMBER_OLD = "\tQPoint _lastMousePosition;\n"
HEADER_MEMBER_NEW = "\tQPoint _lastMousePosition;\n\n\t// XeroGram: falling snowflakes, owned by bodyWidget().\n\tQWidget *_snowfall = nullptr;\n"

CPP_PATCHES = [
    ("includes", INCLUDES_OLD, INCLUDES_NEW),
    ("snowfall class", CLASS_ANCHOR, SNOW_CLASS + CLASS_ANCHOR),
    ("constructor", CTOR_OLD, CTOR_NEW),
    ("raiseSnowfall definition", FIX_ORDER_DEF_OLD, FIX_ORDER_DEF_NEW),
    ("fixOrder", FIX_ORDER_OLD, FIX_ORDER_NEW),
    ("raiseMediaPreview", MEDIA_OLD, MEDIA_NEW),
    ("layer creation", LAYER_OLD, LAYER_NEW),
    ("theme warning", WARNING_OLD, WARNING_NEW),
    ("geometry", GEOMETRY_OLD, GEOMETRY_NEW),
]

HEADER_PATCHES = [
    ("method", HEADER_METHOD_OLD, HEADER_METHOD_NEW),
    ("member", HEADER_MEMBER_OLD, HEADER_MEMBER_NEW),
]


def read(path):
    with open(path, encoding="utf-8", newline="") as handle:
        # Base files arrive with CRLF from git on Windows; anchors use LF.
        return handle.read().replace("\r\n", "\n")


def write(path, text):
    with open(path, "w", encoding="utf-8", newline="") as handle:
        handle.write(text)


def apply(path, patches, marker):
    text = read(path)
    if marker in text:
        print("  = %s: snowfall already present" % path.name)
        return True
    problems = []
    for label, old, new in patches:
        count = text.count(old)
        if count != 1:
            problems.append("%s: anchor '%s' found %d times" % (path.name, label, count))
            continue
        text = text.replace(old, new, 1)
    if problems:
        for problem in problems:
            print("  FAIL " + problem, file=sys.stderr)
        return False
    write(path, text)
    print("  + %s: snowfall installed" % path.name)
    return True


def main():
    if len(sys.argv) != 2:
        print("usage: patch_snowfall.py <tdesktop-source-root>", file=sys.stderr)
        return 2
    root = pathlib.Path(sys.argv[1])
    header = root / "Telegram/SourceFiles/mainwindow.h"
    source = root / "Telegram/SourceFiles/mainwindow.cpp"
    for path in (header, source):
        if not path.is_file():
            print("FAIL: no file %s" % path, file=sys.stderr)
            return 1
    ok = apply(header, HEADER_PATCHES, "raiseSnowfall")
    ok = apply(source, CPP_PATCHES, MARKER) and ok
    if not ok:
        return 1
    checks = {
        header: ["raiseSnowfall", "QWidget *_snowfall"],
        source: ["XeroSnowfall", "raiseSnowfall", "new XeroSnowfall(bodyWidget())"],
    }
    for path, markers in checks.items():
        text = read(path)
        for marker in markers:
            if marker not in text:
                print("FAIL: %s missing '%s'" % (path.name, marker), file=sys.stderr)
                return 1
    print("XeroGram snowfall ready.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
