# Changelog

All notable changes are recorded here. This project follows
[semantic versioning](https://semver.org/).

## [2.2.4] - 2026-12-12

### Fixed

- Up and down outputs pair into covers as they did in `kesteraernoudt/dobiss`, so a cover
  keeps its entity after switching. The partner an up output names in its lock
  (`settings.locks`, NXT 3.0 and later) is taken whatever icon it has; it used to need a
  down icon, and a cover whose down output had another icon was paired by name instead,
  or not at all. Locks are settled for every cover before any pairing by name, so a name
  can no longer take a partner a lock points to. Pairing by name prefers the exact
  spelling, as the old integration compared letter for letter, and among outputs with
  the same name the one on the same module.

## [2.2.3] - 2026-12-12

### Fixed

- Velux covers behave as they did in `kesteraernoudt/dobiss`. A pair whose up output is
  named "… op" or "… open" is driven through a Velux interface, which takes a command
  pulse and stops when up and down are pressed together. Stop now pulses both relays
  instead of dropping them, which a Velux ignores. A Velux stays basic in position mode,
  because a pulse cannot be timed, and is no longer reported as opening or closing for
  the length of the pulse. After a pulse it reports the direction it was sent, unless
  it was stopped. "… open" pairs are roof windows and get the window device class.

## [2.2.2] - 2026-12-12

### Changed

- The warning that the NXT no longer reports a grid meter is only logged while at least
  one grid sensor is enabled. With all of them disabled, nobody is affected, so it is
  a debug line instead. It used to appear after every restart, also for anyone who had
  disabled the grid sensors because they do not use the NXT's energy panel.

## [2.2.1] - 2026-12-12

### Fixed

- The take-over from `kesteraernoudt/dobiss` missed installations that ran timed covers
  on the old default. Timed was on unless the option had been saved as off, so an
  installation that never opened the old options has no `use_timed_covers` key at all,
  and 2.2.0 left it in basic mode. Such covers are now recognised by the travel times
  the old timed covers always published.
- The old "send end position" switch (`send_end_position_cover`) is now taken over as
  a close time of one second. It overrode the close time in the old integration, so it
  replaces it here.

## [2.2.0] - 2026-12-12

### Added

- **Cover settings from `kesteraernoudt/dobiss` are taken over** on the first start
  after switching ([#11](https://github.com/MatthiasVanDE/ha-dobiss-nxt/issues/11)).
  Timed covers become position mode, and the per-cover `travelling_time_up` and
  `travelling_time_down` attributes become per-cover travel times. Until now an
  upgraded installation silently fell back to basic mode, and in position mode to 55
  seconds for every cover. Settings already made in this integration are never
  overwritten.

## [2.1.2] - 2026-12-11

### Fixed

- Home Assistant 2026.12 logged a deprecation warning at startup because the output
  and energy devices set `via_device_id` on their device info dict-style. Device infos
  are dataclasses since 2026.12, and that form stops working in 2027.12. The link to
  the NXT server is now passed to the constructor, which older versions accept too.

## [2.1.1] - 2026-11-24

### Fixed

- 2.1.0 made the monthly peak unavailable while the NXT reads a fallback meter, which
  also hid its `history` attribute: Home Assistant drops the attributes of an
  unavailable entity. Templates that average the capacity tariff over twelve months
  lost the months only Dobiss knew. The sensor now stays available with its history;
  only the current month's value and time read unknown during a fallback.

## [2.1.0] - 2026-11-24

### Changed

- The grid sensors of the energy meter turn **unavailable while the NXT is not reading
  the grid**. When the NXT loses its P1 source it falls back to another meter it knows,
  such as a heat pump sub-meter, and reports that meter's single register as tariff 1
  with tariff 2 null. Grid power, the peaks and the daily totals then describe that
  meter too. Observed live twice: from 2026-09-19 to 2026-11-07, and again from
  2026-11-23. A warning is logged when it happens and an info line when the grid meter
  is back.
- The tariff names were the wrong way round. The NXT's `low` register is tariff 1, which
  a Belgian meter bills as the **day** tariff, and `high` is tariff 2, night and
  weekend. Verified against a HomeWizard P1 meter to the watt-hour. Only the names
  change; unique ids stay the same, so existing entity ids keep their history. Swap the
  entity ids by hand if you want them to match the names.

### Fixed

- Readings that no household connection could produce are dropped: a cumulative
  register that runs backwards or rises faster than 60 kW, a peak above 60 kW (the NXT
  reported a monthly peak of 32 879 kW), and daily totals below zero or above 60 kW for
  24 hours. Months in the peak history that the NXT recorded while it read the wrong
  meter are left out for the same reason.
- 2.0.1 kept a register's last value when the server sent null. That is still the case,
  but it no longer hides a fallback meter: it made the tariff-2 registers look frozen
  rather than missing.

## [2.0.3] - 2026-11-23

### Fixed

- Home Assistant 2026.11 logged a deprecation warning for the climate entities: they
  used `_attr_temperature_unit`, `current_temperature` and `target_temperature`, which
  were renamed to their `native_` counterparts and stop working in 2027.11. The
  entities now use the new names on 2026.11 and later, and keep the old ones on older
  versions, so the minimum Home Assistant version is unchanged.

## [2.0.2] - 2026-09-19

### Fixed

- Covers could not be operated from Home Assistant: `cover.open_cover`,
  `cover.close_cover` and `cover.set_cover_position` failed with
  `'DobissBasicCover' object has no attribute 'async_handle_open_cover'`. The cover base
  class inherited from the integration's own entity but not from `CoverEntity`, so it
  never got the service handlers, the state machine or the position attributes that
  Home Assistant calls into. The physical wall buttons were unaffected throughout.

## [2.0.1] - 2026-09-19

### Fixed

- A cumulative meter register that the server reports as `null` no longer drops its
  sensor to unknown. A missing field means "no reading right now", not "the meter is at
  zero", and blanking it breaks the long-term statistics the energy dashboard is built
  on. Observed live: an NXT stopped reporting its day-tariff registers while the
  night-tariff one kept counting.
- The connection closing while Home Assistant shuts down is no longer logged as an
  outage. Home Assistant does not unload config entries on the way out, so the hub now
  listens for the stop event itself.

## [2.0.0] - 2026-09-19

First release under new maintenance. A rewrite of
[kesteraernoudt/dobiss](https://github.com/kesteraernoudt/dobiss) v1.13, whose last
functional change was in April 2025.

Entity ids, unique ids and device ids are unchanged, so an existing installation keeps
its history, its automations and its dashboards.

### Added

- **The energy meter on address 209.** Grid draw and injection, the cumulative import
  and export registers per tariff, solar production, battery figures, and the
  quarter-hour peak, monthly peak and peak forecast that the Belgian capacity tariff is
  billed on, with twelve months of history. The server was already pushing all of it
  once a minute; nothing was listening.
- **Logical conditions as binary sensors.** What the Dobiss programming itself branches
  on is now readable from Home Assistant.
- **Real availability.** Entities go unavailable when the server stops answering, rather
  than reporting a stale state as if it were current.
- **Position mode for covers**, with a slider, per-cover travel times, and tracking that
  follows the physical wall buttons.
- Delays, logical conditions and the motion-detector action are reachable from the
  `dobiss.turn_on` service.
- Config flow support for reauthentication and reconfiguration.
- A diagnostics download, with the API secret redacted.
- Dutch translation.
- A device tree: every output now hangs under a device that represents the NXT server.

### Changed

- **The `pydobiss` dependency is gone.** The API client lives inside the integration,
  fully typed. The integration now has **no Python requirements at all**.
- **The `xknx==0.9.4` pin is gone** with it. That 2019 release was pinned only for its
  travel calculator, and conflicted with the version Home Assistant's own KNX
  integration needs. Replaced by an internal implementation.
- Tokens now carry a real `exp` claim. The server enforces it; the previous
  implementation put `expiresIn` in the JWT header, which nothing acts on, so its tokens
  never expired.
- Covers deduce their state from a measured run length rather than a name heuristic, and
  pair up on the server's `locks` field when it offers one.
- While a cover moves, the position is published once a second instead of ten times a
  second. A "close everything" run used to write on the order of ten thousand states.
- Output pincodes are no longer published as entity attributes.
- Services renamed: `action_request` is now `action`, `force_update` is now `refresh`,
  and `status_request` is dropped. `turn_on` is now a proper entity service.

### Fixed

- **A Dobiss server that is unreachable at startup no longer kills the integration.**
  Setup now raises `ConfigEntryNotReady`, so Home Assistant retries with a backoff. It
  used to land in `SETUP_ERROR` permanently, which meant a power cut took every Dobiss
  entity down until somebody reloaded by hand.
- **The websocket listener is stopped on unload.** It used to keep running after a
  reload, leaking a task and an HTTP session each time.
- **Services are removed on unload.**
- **`from_pir` sends action 9.** It used to send action 1 with a `9` in `option1`, which
  a relay ignores, so the Dobiss-side motion timer never restarted.
- **An output whose `dimmable` flag is the string `"0"` is no longer dimmable.** The old
  code used `bool()`, and `bool("0")` is `True` in Python.
- **An unknown icon no longer raises.** The icon lookup was an unguarded dict access and
  the server knows more icons than the table did.
- **A channel the server reports as `null` no longer raises.** It left a traceback in
  the log on every full status frame.
- **An unknown subject type no longer breaks discovery**, which would have happened on
  the first Dobiss firmware that introduced one.
- Outputs on the sparse modules (addresses 0 and 1) restore their last known state
  instead of claiming to be off. Those channels are simply absent from the status
  response until they change.

### Removed

- The `number` platform, which existed only to hold a default duration for the climate
  service. That duration is a parameter of the service now.

### Reported upstream

The defects above that also exist in `kesteraernoudt/dobiss` have been reported on that
project's issue tracker.
