"""
gui package — Main GUI and related components
"""

from .main_GUI import HorowaGUI
from .chat_panel import ChatPanel
from .sidebar import IconSidebar
from .models_panel import ModelsPanel
from .settings_panel import SettingsPanel
from .download_panel import DownloadsPanel

__all__ = [
    'HorowaGUI',
    'ChatPanel',
    'IconSidebar',
    'ModelsPanel',
    'SettingsPanel',
    'DownloadsPanel',   # was 'DownloadPanel' — didn't match the actual class name
]