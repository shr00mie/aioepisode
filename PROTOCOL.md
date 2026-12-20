# Why aioepisode uses the websocket API

`aioepisode` communicates with Episode EA-RSP amplifiers through the websocket API used by the amplifier's own web interface: `ws://<host>/ws` on port 80. Earlier versions used the TCP JSON API on port 8080.

This note summarizes protocol behavior found by static analysis of the EA-RSP-8D-100 firmware images `343.108.116` and `346.109.117`, together with read-only and reversible checks on a live EA-RSP-8D-100 running firmware `20201110.337.108`. It covers protocol behavior only.

## TCP API on port 8080

The TCP interface is implemented by `ApiControl`. It has these problems for a client that needs accurate state:

- **Turn-on volume mirrors maximum volume.** The `get_turnonvol` handler has no `break`, so execution continues into `get_maxvol`. The reply contains `"value"` twice, and standard JSON parsers keep the second value, which is the maximum volume. The bug is present in firmware 343 and 346. On the live amplifier, TCP `get_turnonvol` returned 80 for every zone, equal to the maximum volume of 80, while the websocket snapshot reported the actual turn-on volume of 70. A change made in the web UI could push the true turn-on volume to TCP clients, so polling and push notifications disagreed.
- **Audio-sense reads return the wrong value.** `get_audiosense` is registered twice in the command map. The second registration replaces the handler that returns the `audiosense_enable` setting with one that returns the live audio-sense state.
- **Automatic power mode cannot be set.** `set_automode` is a stub that always returns status `900`. The working setter is used by the websocket handler.
- **Volume-step index type differs.** `set_outputvolsign`, added in firmware 346, requires `index` to be a JSON string such as `"0"`. Every other indexed command requires an integer index. An integer index is rejected with status `401`.
- **Input names use a different field.** `set_inputname` reads `name` from each array element, while `set_outputname` reads `value`.
- **Framing is fragile.** The server clears its receive buffer before every read and passes that read directly to the JSON parser, so a request split across packets fails. Two messages received together result in only the first being processed. Responses have no terminator.
- **A full state read is slow.** Each setting is a separate command, and commands are paced to avoid overloading the amplifier. Reading the whole amplifier takes many sequential requests.
- **Unsolicited messages look like replies.** Updates pushed to TCP clients use ordinary `get_*` types. A pushed message can arrive while a request is waiting for its reply.
- **Failed commands stall the server.** Failed `set_*` commands cause broadcasts to websocket clients with a 100 ms pause between them, which blocks the TCP event loop.
- **Reply generation leaks memory.** JSON strings produced for replies and notifications are not released.
- **Voltage Trigger standby looked like an error.** Status `701` indicates standby while the power mode is Voltage Trigger. The earlier client raised an error for it.

## Websocket API at `ws://<host>/ws`

The web interface connects to `/ws` on port 80. nginx forwards that path to the `WSHandle` server on port 3000.

- **One request returns the full state.** `{"type":"configure","direction":"get","section":"all"}` returns `deviceinfo`, `networkinfo`, and `amp_setttings`. The key `amp_setttings` is spelled with three `t`s in the firmware and the web interface. Live reads took about 30 ms.
- **Turn-on volume is accurate.** The snapshot contains `turnon_volume` separately from `max_volume`.
- **The model is reported directly.** `deviceinfo.devicemodel` contains the model, for example `EA-RSP-8D-100`, along with the firmware version and the power mode in `autoonmethod`.
- **Writes return the updated state.** A `configure` / `put` / `all` request returns the full updated snapshot, including when the amplifier is in standby.
- **Power state is in the status.** `200` means on. `700`, `701`, and `702` mean standby in Power Button, Voltage Trigger, and Audio Sense modes.
- **Connections can coexist.** Five simultaneous websocket connections, together with a connection on port 3000 and a TCP connection on port 8080, all stayed open. A valid login on a second connection did not disconnect the first.
- **Other clients' changes are not pushed.** A second websocket client received no message when another client changed a setting, so clients poll `configure`.
- **Login is shared.** The login state is global across websocket clients. Closing a connection must not send `logout`, because that would sign out a browser using the web interface.
- **Unauthenticated status hides power state.** An unauthenticated `configure` response can contain the settings with status `402`, which replaces the power status. The client logs in so the power status is accurate, and logs in again after status `402`, `405`, or `408`.
- **Write key spelling matters.** The web interface pages send `changed_item`. The unused `js/wshandler.js` uses `changed-item`, which the amplifier rejects with `{}`.
- **Mute values differ from TCP.** A muted output reads as `on`. An unmuted output reads as `off` or `1`. Mute writes use `on` and `off`.
- **Writes use string indexes.** Indexed values are sent as `{"index": "<index>", "value": "<value>"}`.
- **Encrypted websocket is unavailable.** `wss://<host>/ws` on port 443 refused connections on the live amplifier.

An earlier comparison recommended keeping TCP because websocket login is global and failed websocket logins can lock login for 30 minutes. Live checks showed that concurrent websocket connections and logins did not disconnect each other. The client therefore logs in with the configured credentials and never sends `logout`.

## Connection settings

Existing configuration stores port `8080`, which was the TCP API port. When the configured port is `8080`, the client connects to `ws://<host>:80/ws`. Any other configured port is used directly, so `ws://<host>:3000/ws` also works. Stored configuration and unique IDs remain unchanged.

## Known limits

- DSP parameters such as tilt, crossover, delay, and limiter belong to EQ presets. The web interface edits the preset selected by `current_eq_preset`. On the live firmware, requesting a specific preset with `eq_settings`, section `dsp_preset`, and `dspItem` returned the preset named `FLAT` even when another preset was requested. The client uses a returned preset only when its name matches the preset assigned to the zone. Otherwise the optional DSP values keep their defaults. Optional DSP controls are disabled by default.
- The temperature sensor is disabled by default. Temperature was absent from websocket responses while the live amplifier was in standby, matching TCP `get_temperature`, which returned status `700` in standby. The amplifier remained in standby during the read-only checks, so temperature while powered on was not observed. The sensor stays unavailable when the response omits temperature.
