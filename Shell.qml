import QtQuick
import qs.Commons as Commons

// The ONLY file in this plugin that imports Omarchy's shell internals (qs.Commons).
// Panel.qml loads it through a Loader and falls back to plain colors when it
// fails, so a rename inside Omarchy (like OmarchyColor -> Color in 4.5) costs
// one line here and never takes the panel down.
Item {
  id: root

  readonly property color bg: Commons.Color.menu.background
  readonly property color text: Commons.Color.menu.text
  readonly property color dim: Qt.darker(Commons.Color.menu.text, 1.45)
  readonly property color accent: Commons.Color.accent
  readonly property color border: Commons.Color.menu.border
  readonly property color scrim: Commons.Color.menu.scrim
  readonly property color urgent: Commons.Color.urgent
  readonly property color softFill: Qt.tint(Commons.Color.menu.background, Qt.rgba(Commons.Color.menu.text.r, Commons.Color.menu.text.g, Commons.Color.menu.text.b, 0.07))
  readonly property string font: Commons.Style.font.menuFamily
  readonly property real radius: Commons.Style.cornerRadius

  function space(px) { return Commons.Style.space(px) }
  function duration(ms) { return Commons.Style.duration(ms) }
  function tr(key, fallback) { return strings.t(key, fallback) }
  function trn(key, count, fallback) { return strings.tn(key, count, fallback) }

  Commons.Translations { id: strings; directory: Qt.resolvedUrl("i18n") }
}
