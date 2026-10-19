"""Select PyQt's matching platform plugin after OpenCV changes its location."""
try:
    import cv2  # noqa: F401
    import os
    from PyQt5.QtCore import QLibraryInfo

    os.environ['QT_QPA_PLATFORM_PLUGIN_PATH'] = os.path.join(
        QLibraryInfo.location(QLibraryInfo.PluginsPath), 'platforms'
    )
except ImportError:
    # The frozen Task runtime is installed on first use by the provided wrapper.
    pass
