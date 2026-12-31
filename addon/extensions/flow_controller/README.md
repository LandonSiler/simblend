# SimBlend Controller 0.2.1

Runs Arduino C++ and MicroPython programs on the simulated boards of SimBlend. The program reads the real voltages of the
simulation and drives the pins, so it can blink an LED, read a sensor or switch a pump of the 3D scene through a relay.

## Install

1. It comes with SimBlend 0.44.0 and is on from the start. Its settings are in the **Sim Config** tab. If you have the older separate add-on, press **Move Over** there.
2. For Arduino sketches you need a C++ compiler. If you have none, press **Get a Compiler** on its page in the Sim Config tab or beside the
   program. It downloads Zig, a free compiler of about 100 MB, from the Python package index. MicroPython works without it.

## Write a program

1. In the Breadboard, click a board and press **Code** on its card. The program that does what the board's pin rules say is there already, and it is what runs. A board without rules gets a small one that blinks its own LED.
2. Choose **Arduino C++** or **MicroPython**.
3. **Edit Here** opens Blender's text editor. **Open in Editor** opens VS Code or another editor, and what you save there goes on the
   board at once.
4. Press **Run**, then play the timeline. **Serial** shows what the program prints, and you can type something back.

Mistakes are listed with their line, and a click takes you there. MicroPython is checked by pyflakes, the open source checker that is in the zip,
and C++ by the compiler. VS Code's own editor can't be built into Blender, because Blender has no web view.

## Waiting for you

A program that waits for a button or for typed text does not stop the simulation. When you press or type, everything from that frame
on is worked out again, and it goes on from there. With Run Length on Timeline or Fit Program, what you typed is kept with its time, so that a replay and
a render are the same.

## Programs from other people

A program can do anything on your computer that you can, just like any other program. So a program that came with a .blend file, or that an
AI wrote, does not run until you have looked at it and pressed **Allow and Run**. Every change by someone else asks again.

## What works, and what does not

- A sketch is compiled for your computer and not for the chip, so it runs fast, but the chip itself is not emulated. Registers are only there in part, and
  an `int` has 32 bits, not 16 as on an Uno.
- Arduino: pins, analog reading, PWM, `tone`, interrupts, Serial, `String`, timing, `Servo` and `EEPROM`. Other libraries are not included, and the extension tells
  you which one is missing.
- MicroPython: it runs on Blender's Python with the modules of a board: `machine` (Pin, ADC, PWM, Timer), `time`, `asyncio`, `neopixel`, `dht`, `ds18x20` and
  others. There is no radio, so Wi-Fi and Bluetooth do not connect.
- An Uno, Nano or Mega runs MicroPython here, but has too little memory for it in reality. The circuit check tells you so.
- Time in the program is time of the simulation. A loop that never waits and never uses a pin is stopped.
