import QtQuick 2.15
import QtQuick.Window 2.15

// A bundled line icon, tinted with any theme color via IconProvider
Item {
    id: root
    property string name: ""
    property color tint: (typeof theme !== "undefined" && theme && theme.text1) ? theme.text1 : "#ECF2EE"
    property int size: 16
    property bool mirror: false
    readonly property int dprScale: Math.max(2, Math.ceil((typeof Screen !== "undefined" && Screen && Screen.devicePixelRatio > 0) ? Screen.devicePixelRatio : 2))

    implicitWidth: size
    implicitHeight: size
    Accessible.ignored: true

    Image {
        anchors.fill: parent
        sourceSize.width: root.size * root.dprScale
        sourceSize.height: root.size * root.dprScale
        smooth: true
        fillMode: Image.PreserveAspectFit
        mirror: root.mirror
        source: root.name.length ? "image://icons/" + root.name + "?color=" + root.tint.toString().replace("#", "") : ""
    }
}
