import QtQuick

// One key cap: "Cmd", "Space", "K". `ghost` is the dashed "?" that waits for a key.
Rectangle {
  id: cap
  property var theme: null
  property string label: ""
  property bool ghost: false
  property real size: 86   // height in theme pixels

  readonly property real unit: cap.size / 86
  implicitHeight: theme.space(cap.size)
  implicitWidth: Math.max(implicitHeight, capText.implicitWidth + 2 * theme.space(22 * cap.unit))
  radius: theme.radius
  color: ghost ? "transparent" : theme.softFill
  border.width: ghost ? 2 : 1
  border.color: ghost ? theme.border : theme.accent

  Text {
    id: capText
    anchors.centerIn: parent
    text: cap.label
    textFormat: Text.PlainText
    color: cap.ghost ? cap.theme.dim : cap.theme.text
    font.family: cap.theme.font
    font.pixelSize: cap.theme.space(34 * cap.unit)
    font.bold: true
  }
}
