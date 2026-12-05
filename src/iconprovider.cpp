#include "iconprovider.h"

#include <QFile>
#include <QImage>
#include <QPainter>
#include <QSvgRenderer>

IconProvider::IconProvider() : QQuickImageProvider(QQuickImageProvider::Image) {}

QImage IconProvider::requestImage(const QString &id, QSize *size, const QSize &requestedSize) {
    const QString name = id.section('?', 0, 0);
    const QString color = id.section("color=", 1, 1);
    const QSize target = requestedSize.isValid() && !requestedSize.isEmpty() ? requestedSize : QSize(48, 48);

    QImage image(target, QImage::Format_ARGB32_Premultiplied);
    image.fill(Qt::transparent);

    QFile file(":/assets/icons/" + name + ".svg");
    if (file.open(QIODevice::ReadOnly)) {
        QByteArray svg = file.readAll();
        QString cleanColor = color.trimmed();
        if (cleanColor.startsWith('#')) {
            cleanColor.remove(0, 1);
        }

        double opacity = 1.0;
        QByteArray replaceColor("#ffffff");
        if (cleanColor.length() == 8) {
            bool ok = false;
            const int alphaByte = cleanColor.left(2).toInt(&ok, 16);
            if (ok) {
                opacity = qBound(0.0, alphaByte / 255.0, 1.0);
            }
            replaceColor = "#" + cleanColor.mid(2).toLatin1();
        } else if (cleanColor.length() == 6 || cleanColor.length() == 3) {
            replaceColor = "#" + cleanColor.toLatin1();
        }

        svg.replace("currentColor", replaceColor);
        QSvgRenderer renderer(svg);
        if (renderer.isValid()) {
            QSizeF defSize = renderer.defaultSize();
            if (defSize.isEmpty()) {
                defSize = QSizeF(target);
            }
            const QSizeF scaled = defSize.scaled(QSizeF(target), Qt::KeepAspectRatio);
            const QRectF renderRect(
                (target.width() - scaled.width()) / 2.0,
                (target.height() - scaled.height()) / 2.0,
                scaled.width(),
                scaled.height()
            );
            QPainter painter(&image);
            painter.setRenderHint(QPainter::Antialiasing, true);
            painter.setRenderHint(QPainter::SmoothPixmapTransform, true);
            if (opacity < 1.0) {
                painter.setOpacity(opacity);
            }
            renderer.render(&painter, renderRect);
        }
    }
    if (size)
        *size = target;
    return image;
}
