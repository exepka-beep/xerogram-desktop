#pragma once

#include <QtCore/QSettings>

namespace XeroSnowSettings {

struct Options {
    bool enabled = false;
    bool dense = false;
    bool slow = false;
};

inline QSettings Storage() {
    return QSettings(QSettings::UserScope, QString::fromLatin1("XeroGram"), QString::fromLatin1("Desktop"));
}

inline Options &Current() {
    static auto value = [] {
        auto settings = Storage();
        return Options{
            settings.value(QString::fromLatin1("snow/enabled"), false).toBool(),
            settings.value(QString::fromLatin1("snow/dense"), false).toBool(),
            settings.value(QString::fromLatin1("snow/slow"), false).toBool(),
        };
    }();
    return value;
}

inline void Set(bool Options::*field, bool value) {
    Current().*field = value;
    auto settings = Storage();
    settings.setValue(QString::fromLatin1("snow/enabled"), Current().enabled);
    settings.setValue(QString::fromLatin1("snow/dense"), Current().dense);
    settings.setValue(QString::fromLatin1("snow/slow"), Current().slow);
}

} // namespace XeroSnowSettings
