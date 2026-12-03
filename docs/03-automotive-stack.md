# Automotive communication stack: AUTOSAR Classic and Linux

How the CAN communication stack of an AUTOSAR Classic Platform ECU maps onto
what this layer uses on Linux, from the CAN controller up to UDS diagnostics.
Each row names the Linux part that does the job and what this layer has, or
does not have, for it.

The Linux and layer columns come from this layer's files and from logs taken on
the board. The AUTOSAR column names the module and its job in one line. The Dcm
and Dem rows follow the AUTOSAR CP R25-11 specifications (SWS); the other rows
have not been checked against their SWS documents, which are not among this
project's sources.

## The stack side by side

| Concern | AUTOSAR Classic | Linux | This layer |
|---|---|---|---|
| CAN controller | Can (driver) | A network device driver: `flexcan` for the SoC's controller, `gs_usb` for a USB adapter, `vcan` for a virtual bus | `flexcan1` on the board, wired to a TJA1051T/3 transceiver on header J27; a CANable adapter with candleLight firmware (`gs_usb`) as the far end; `vcan` for tests without hardware |
| Transceiver | CanTrcv | Part of the device tree: the transceiver's standby pin is a fixed regulator that `flexcan` switches when the interface opens and closes | Vendor device tree, unchanged; the pin measured at about 0 V with `can0` up and 3.3 V with it down |
| Bit rate and controller settings | Set in configuration tools (EB tresos, Vector Configurator), generated as code and compiled in | Set at run time over netlink: `ip link set can0 up type can bitrate 500000` | Set by hand after each boot; nothing in the image brings `can0` up |
| Controller state, bus-off | CanSM | `can_dev` reports the state (ERROR-ACTIVE, ERROR-PASSIVE, BUS-OFF) and error counters; restart after bus-off is an interface setting (`restart-ms`) | ERROR-ACTIVE with error counters 0/0 on the two-node bus; `restart-ms 0`; bus-off recovery not tried |
| Frames to and from applications | CanIf, PduR | The socket layer: each socket binds to an interface and receives every frame its filters match; there is no routing module | `can-demo` (C and Python): a raw socket that sends one frame and prints what it receives |
| Transport protocol (ISO 15765-2) | CanTp | `can-isotp`, a kernel module: segmentation, flow control and reassembly behind a `SOCK_DGRAM` socket | Built from a kernel configuration fragment (`CONFIG_CAN_ISOTP=m`); no layer in the vendor BSP enables it. Physical addressing only, 0x7E0/0x7E8 |
| Diagnostic services (ISO 14229-1) | Dcm: network-independent, receives each diagnostic message whole from PduR | No kernel part: a user-space program on an ISO-TP socket | `uds-server`: 0x10, 0x22, 0x27, 0x2E |
| Fault memory (DTCs) | Dem: processes and stores diagnostic events, and gives the Dcm fault information such as the stored DTCs | No kernel part | None: no DTCs, no 0x19 or 0x14 |

## What changes on Linux

- **Configuration moves to run time.** The bit rate, the ISO-TP options and the
  CAN IDs are given when the interface comes up or the socket is bound, not
  fixed in the build. In this layer they are command-line arguments and kernel
  defaults.
- **One `read()` is one UDS request.** `can-isotp` reassembles the segments in
  the kernel, so the server reads a complete request and writes a complete
  response, however many frames it takes (`uds-server.c:5–7`). A 20-byte
  WriteDataByIdentifier request goes out as a first frame and two consecutive
  frames, with the server's flow control in between.
- **The kernel defaults show on the bus.** The server sets no ISO-TP socket
  options, so the flow control it sends is `30 00 00`: clear to send, block
  size 0, STmin 0, the receive defaults in the kernel's `isotp.h`. Frames are
  not padded to 8 bytes: a single frame `02 27 01` goes out with a length of 3,
  and the flow control with a length of 3.
- **Every application sees the bus.** There is no PduR deciding who gets which
  PDU: any program can open a raw socket on `can0` and receive, or send,
  anything. `candump` beside the server shows every frame of a diagnostic
  session.
- **The sender's own frames come back.** SocketCAN echoes a sent frame to the
  other sockets on the same host once the controller has sent it. In loopback
  mode FlexCAN also receives the frame in hardware, so each frame arrived
  twice; the two copies were told apart on the board, and in the kernel source
  the echo comes from the transmit-complete interrupt and the second copy from
  a receive mailbox.
- **A virtual bus for tests.** `vcan` runs the same sockets with no hardware.
  The UDS tests run on the build host over `vcan0`.

## Diagnostics: what the UDS server does

| Service | Supported |
|---|---|
| 0x10 DiagnosticSessionControl | Default (0x01) and extended (0x03). The response reports P2 50 ms and P2* 5000 ms |
| 0x22 ReadDataByIdentifier | One DID per request: 0xF190 (VIN), 0xF187 |
| 0x27 SecurityAccess | Level 1, extended session only. The key is the seed XORed with a constant, a demonstration and not security. A session change locks again; three wrong keys lock out requestSeed for 10 s |
| 0x2E WriteDataByIdentifier | 0xF190 only, 17 bytes, extended session and unlocked |
| Anything else | Negative response 0x7F with an NRC |

Not implemented: functional addressing (0x7DF), the S3 session timeout,
TesterPresent (0x3E), several DIDs in one 0x22 request (`uds-server.c:22–23`).

The server and the tests were drafted by Claude; they were built into the
image and checked on the board by the author.

## Results

| Test | What happened |
|---|---|
| Two nodes, classical CAN | `can0` (FlexCAN) and `can1` (CANable, `gs_usb`) at 500 kbit/s, frames received in both directions; `can0` ERROR-ACTIVE, error counters 0/0. `gs_usb` does not report error counters |
| UDS over `vcan0` on the board | Ten requests across the four services, each with the expected response |
| UDS over the physical bus | The same ten requests between `can0` and `can1` on the board, the server on `can1`, `isotpsend` and `isotprecv` on `can0`. Twice the exchange stopped on the CANable's side: the first time `can0` went ERROR-PASSIVE and sent nothing; the second time a response counted as sent on `can1` never reached `can0`. After unplugging and replugging the CANable's USB cable all ten passed, and again with the server from the image |
| UDS tests on the build host | 15 pytest tests with udsoncan as the tester over `vcan0`, all passing. They check the server's own behaviour and are regression tests, not a conformance test against ISO 14229-1 |

- Both ends of the physical bus are on the same board: there was no separate
  ECU and no vehicle.
- Why the CANable stopped answering was not found.

## Not done

- **CAN FD.** The CANable's chip supports it, but the candleLight firmware on
  it does not, and FD was not used on the board.
- **Bringing `can0` up at boot**, with its bit rate, and **bus-off recovery**.
- **Functional addressing, the S3 timeout and TesterPresent** in the server.
- **The UDS tests on the board.** They run on the build host only.
- **Signals (Com), network management and DTCs**: nothing in this layer
  corresponds to them.
- **Checking the other AUTOSAR rows** (Can, CanTrcv, CanIf, PduR, CanSM,
  CanTp) against their SWS documents.

## Reproducing

```
# board
modprobe can-isotp
ip link set can0 up type can bitrate 500000
ip link set can1 up type can bitrate 500000
uds-server can1 &
candump -tA can0 &
isotprecv -s 7E0 -d 7E8 -l can0 &
echo 10 03 | isotpsend -s 7E0 -d 7E8 can0     # 50 03 00 32 01 F4
echo 22 F1 90 | isotpsend -s 7E0 -d 7E8 can0
```

```
# build host, from tests/ (see tests/uds/README.md)
sudo modprobe vcan && sudo modprobe can-isotp
sudo ip link add dev vcan0 type vcan && sudo ip link set vcan0 up
gcc -Wall -Wextra -o /tmp/uds-server ../meta-yongchun-distro/recipes-examples/uds-server/files/uds-server.c
UDS_SERVER=/tmp/uds-server uv run pytest uds -v
```

## References

- Layers: the kernel fragments `can-usb.cfg` in
  `meta-yongchun-bsp/recipes-kernel/linux/linux-imx/`, and `can-isotp.cfg` and
  `can-vcan.cfg` in `meta-yongchun-distro/dynamic-layers/fsl-bsp-release/recipes-kernel/linux/linux-imx/`;
  `meta-yongchun-distro/recipes-examples/can-demo/`;
  `meta-yongchun-distro/recipes-examples/uds-server/`; `tests/uds/`;
  `meta-yongchun-distro/recipes-core/images/yongchun-image.bb`
- Kernel (linux-imx, the board's tree): `net/can/isotp.c`,
  `include/uapi/linux/can/isotp.h`
- Kernel (mainline v6.18): `net/can/af_can.c`, `net/can/raw.c`,
  `drivers/net/can/flexcan/flexcan-core.c`, `drivers/net/can/dev/skb.c`
- AUTOSAR CP R25-11: SWS Diagnostic Communication Manager (Document ID 18),
  p.25; SWS Diagnostic Event Manager (Document ID 19), p.24
- NXP UM12340 Rev. 3 (FRDM-IMX8MPLUS user manual), the CAN section
- bsp-scratch `sources/build-logs/imx8mp/2026-09-17-meta-imx-layer-structure.md` (no
  vendor layer enables `CAN_ISOTP`)
- bsp-scratch `sources/build-logs/imx8mp/2026-10-13-socketcan-vcan-flexcan-loopback.md`
  and its addendum
- bsp-scratch `sources/build-logs/imx8mp/2026-10-14-socketcan-python-echo-vs-self-reception.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-10-14-socketcan-canable-candlelight-two-node.md`
  and its addendum
- bsp-scratch `sources/build-logs/imx8mp/2026-11-04-uds-server-on-board.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-07-uds-server-v2-on-board.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-06-uds-pytest-udsoncan-vcan.md`
- bsp-scratch `sources/build-logs/imx8mp/2026-11-08-uds-tests-in-layer-python-server.md`
