# 002: Plan

## Components
- `service.py`: `create_/update_/delete_location`, `location_tree`, `phrase`, `location_path`, `search_cost`, `ancestors`.
- `locations.yaml` in the world repo. `home` and `elsewhere` are created at bootstrap and protected.

## Risks
- Phrase grammar edge cases ("Top of the nightstand" reads fine; "Cushions of the sofa" is borderline). Use the `phrase` override for awkward ones.
- Deleting a place that old sightings reference: allowed if nothing is *currently* there. The locator ignores unknown places.
