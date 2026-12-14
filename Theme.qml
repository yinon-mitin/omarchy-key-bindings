import QtQuick

// The panel's colors, fonts and strings. They come from Shell.qml (the one file
// that touches Omarchy's shell internals); if that fails to load, because an
// Omarchy update renamed something in it, plain values keep the panel working.
Item {
  id: root
  readonly property var theme: loader.item ? loader.item : plain

  Loader { id: loader; source: "Shell.qml" }

  QtObject {
    id: plain
    readonly property color bg: "#1d2021"
    readonly property color text: "#ebdbb2"
    readonly property color dim: "#a89984"
    readonly property color accent: "#fabd2f"
    readonly property color border: "#504945"
    readonly property color scrim: "#99000000"
    readonly property color urgent: "#fb4934"
    readonly property color softFill: "#2a2c2d"
    readonly property string font: "sans-serif"
    readonly property real radius: 8
    function space(px) { return px }
    function duration(ms) { return ms }
    function tr(key, fallback) { return fallback }
    function trn(key, count, fallback) { return fallback }
  }
}
