from unittest.mock import patch

from azerlator import desktop_window

ROOMY_HEIGHT = 4000
COMPACT_SCALE = 0.75
POINTS_PER_INCH = 72
BASE_DPI = 96


def give_room(case, root):
    usual = root.tk.call("tk", "scaling")
    case.addCleanup(root.tk.call, "tk", "scaling", usual)
    root.tk.call("tk", "scaling", COMPACT_SCALE * BASE_DPI / POINTS_PER_INCH)
    real =desktop_window.work_area
    real_primary = desktop_window.primary_work_area

    def roomy(handle):
        area = real(handle)
        return None if area is None else (area[0], area[1], area[2], area[1] + ROOMY_HEIGHT)

    def roomy_primary():
        area = real_primary()
        return None if area is None else (area[0], area[1], area[2], area[1] + ROOMY_HEIGHT)

    case.enterContext(patch.object(desktop_window, "MAX_HEIGHT", ROOMY_HEIGHT))
    case.enterContext(patch.object(desktop_window, "work_area", roomy))
    case.enterContext(patch.object(desktop_window, "primary_work_area", roomy_primary))
