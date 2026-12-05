from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True)
class Arguments:
    background: bool = False
    install_addon: bool = False
    quit: bool = False
    uninstall_cleanup: bool = False
    delete_data: bool = False


FLAG_FIELDS = {
    "--background": "background",
    "--install-addon": "install_addon",
    "--quit": "quit",
    "--uninstall-cleanup": "uninstall_cleanup",
    "--delete-data": "delete_data",
}


def parse(argv: Sequence[str]) -> Arguments:
    values: dict[str, bool] = {}
    for argument in argv:
        field = FLAG_FIELDS.get(argument)
        if field is None:
            raise ValueError("Unsupported command line argument")
        values[field] = True
    result = Arguments(**values)
    if result.delete_data and not result.uninstall_cleanup:
        raise ValueError("--delete-data must be used together with --uninstall-cleanup")
    return result
