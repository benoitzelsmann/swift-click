"""Advanced navigation preference, persisted without changing gesture assignments."""
import copy


def save_navigation(window):
    configuration = copy.deepcopy(window.controller.config)
    configuration["navigation"] = {"press_ms": window.route_duration.value(),
                                   "route_via": window.route_via.currentData(),
                                   "intensity_clicks": window.intensity_clicks.value()}
    try:
        window.controller.save(configuration)
        window.message("Route timing saved")
    except (OSError, ValueError) as exc:
        window.show_error(str(exc))
