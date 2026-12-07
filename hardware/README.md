# hardware/ — Members 4 & 5: Robot Firmware & Wiring

The robot is "dumb but safe": it executes one single-character command at a time, received over Bluetooth (HC-05, 9600 baud) from the navigation PC.

## Command protocol
| Char | Action | Notes |
|---|---|---|
| `F` | Drive forward **one grid cell** | Then stop. Calibrate the duration or use encoders. |
| `L` | Rotate **90° left** in place | |
| `R` | Rotate **90° right** in place | |
| `S` | **Stop** all motors | Also used for SAFETY HOLD (electrical room). |
| `W` | Water pump **ON** | Only ever sent when the robot is facing a fire in a water-allowed zone. |
| `X` | Water pump **OFF** | |

Ignore every other byte (`\r`, `\n`, noise).

**Failsafe (required):** if no command arrives for 3 s, stop the motors **and** switch the pump off.

## Minimal Arduino sketch (starting point)
```cpp
#include <SoftwareSerial.h>
SoftwareSerial bt(10, 11);           // RX, TX  (HC-05 TX -> D10, HC-05 RX <- D11 via divider)
const int PUMP = 7;                  // relay / MOSFET gate
unsigned long lastCmd = 0;

void stopMotors() { /* set L298N IN1..IN4 LOW */ }
void forwardOneCell() { /* drive, delay(calibrated), stopMotors() */ }
void turn(bool left) { /* spin in place, delay(calibrated), stopMotors() */ }

void setup() { bt.begin(9600); pinMode(PUMP, OUTPUT); digitalWrite(PUMP, LOW); }

void loop() {
  if (bt.available()) {
    char c = bt.read();
    lastCmd = millis();
    switch (c) {
      case 'F': forwardOneCell(); break;
      case 'L': turn(true);       break;
      case 'R': turn(false);      break;
      case 'S': stopMotors();     break;
      case 'W': digitalWrite(PUMP, HIGH); break;
      case 'X': digitalWrite(PUMP, LOW);  break;
      default: break;            // ignore anything else
    }
  }
  if (millis() - lastCmd > 3000) { stopMotors(); digitalWrite(PUMP, LOW); }  // link-loss failsafe
}
```
On an **ESP32**, use `HardwareSerial` (e.g. `Serial2`) instead of `SoftwareSerial`, or its built-in Bluetooth Classic (`BluetoothSerial`) instead of the HC-05.

## Wiring checklist
- **HC-05:** VCC 5 V, GND common. HC-05 **TX → Arduino RX** directly. **Arduino TX → HC-05 RX through a voltage divider** (e.g. 1 kΩ / 2 kΩ), because HC-05 RX is 3.3 V logic.
- **Motors:** L298N (or TB6612) driver. Enable pins on PWM outputs if you need speed control.
- **Pump:** driven through a relay module or logic-level MOSFET, **never directly from a pin**. Add a flyback diode across the pump.
- **Power:** a separate battery for motors and pump, with **common ground** with the Arduino. A brown-out from the pump otherwise resets the board.

## Suggested files
```
hardware/
  firmware/robot/robot.ino
  wiring/diagram.png        # Fritzing / photo
  calibration.md            # ms per cell, ms per 90° turn
```

## Bench test without the PC software
Pair the HC-05 with a phone and use any "Bluetooth serial terminal" app to send `F`, `L`, `R`, `S`, `W`, `X` by hand. Then test the failsafe by switching the phone's Bluetooth off.
