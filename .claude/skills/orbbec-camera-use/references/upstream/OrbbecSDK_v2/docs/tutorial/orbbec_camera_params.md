# Camera parameters by model

Derived from [the pinned original HTML](orbbec_camera_params.html). Original SHA256: `fbc05e64fb6f30e20298235ff3c92298d2f12e0c4917f82e08e1c78a4c0c3870`.

Values may change with firmware. These are documented values, not current device readings or runtime support.
Keep model-column groups, units, conditions and literal `None` unchanged. `None` is not converted to zero, false or a support verdict.
Query the target device property type, permission and range before writing, then read back and check the data effect.

## Color Mirror

Category: Color Parameters.
Original HTML lines: 330–343.

Inverting images or data horizontally

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | true: Mirror<br>false: Normal |
| Gemini 335L/336L<br>335Lg/335Le | true: Mirror<br>false: Normal |
| Gemini 435Le | true: Mirror<br>false: Normal |
| Gemini 2 | true: Mirror<br>false: Normal |
| Gemini 2L | true: Mirror<br>false: Normal |
| Femto Bolt | true: Mirror<br>false: Normal |
| Femto Mega | true: Mirror<br>false: Normal |
| Femto Mega I | true: Mirror<br>false: Normal |
| Gemini 345Lg | true: Mirror<br>false: Normal |
| Gemini 345 | true: Mirror<br>false: Normal |

## Color Flip

Category: Color Parameters.
Original HTML lines: 344–357.

Inverting images or data vertically

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | true: Flip<br>false: Normal |
| Gemini 335L/336L<br>335Lg/335Le | true: Flip<br>false: Normal |
| Gemini 435Le | true: Flip<br>false: Normal |
| Gemini 2 | true: Flip<br>false: Normal |
| Gemini 2L | true: Flip<br>false: Normal |
| Femto Bolt | true: Flip<br>false: Normal |
| Femto Mega | true: Flip<br>false: Normal |
| Femto Mega I | true: Flip<br>false: Normal |
| Gemini 345Lg | true: Flip<br>false: Normal |
| Gemini 345 | true: Flip<br>false: Normal |

## Color Rotate

Category: Color Parameters.
Original HTML lines: 358–371.

Turning an image by a specific angle

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 335L/336L<br>335Lg/335Le | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 435Le | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 2 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 2L | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Bolt | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Mega | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Mega I | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 345Lg | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 345 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |

## Color Auto Exposure Priority

Category: Color Parameters.
Original HTML lines: 372–385.

It must be used in Free Run mode. When enabled, exposure is prioritized, allowing the frame rate to be reduced.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | false: Disable<br>true: Enable |
| Gemini 335L/336L<br>335Lg/335Le | false: Disable<br>true: Enable |
| Gemini 435Le | None |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Color Auto Exposure

Category: Color Parameters.
Original HTML lines: 386–399.

Enables or disables automatic exposure adjustment.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | false: Disable<br>true: Enable |
| Gemini 335L/336L<br>335Lg/335Le | false: Disable<br>true: Enable |
| Gemini 435Le | false: Disable<br>true: Enable |
| Gemini 2 | false: Disable<br>true: Enable |
| Gemini 2L | false: Disable<br>true: Enable |
| Femto Bolt | false: Disable<br>true: Enable |
| Femto Mega | false: Disable<br>true: Enable |
| Femto Mega I | false: Disable<br>true: Enable |
| Gemini 345Lg | false: Disable<br>true: Enable |
| Gemini 345 | false: Disable<br>true: Enable |

## Color AE Max Exposure

Category: Color Parameters.
Original HTML lines: 400–413.

Maximum correction value for AE exposure that limits the corresponding frame rate.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 1 - 1665 (unit:100us) |
| Gemini 335L/336L<br>335Lg/335Le | 1 - 1999 (unit:100us) |
| Gemini 435Le | None |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Color AE ROI

Category: Color Parameters.
Original HTML lines: 414–427.

AE ROI allows the user to specify a rectangular region. AE then performs exposure control based on the brightness of this region, enabling the target object to achieve a appropriate brightness.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | ROI smaller than image resolution |
| Gemini 335L/336L<br>335Lg/335Le | ROI smaller than image resolution |
| Gemini 435Le | ROI smaller than image resolution |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Color Exposure

Category: Color Parameters.
Original HTML lines: 428–441.

Sets the absolute exposure time when auto-exposure is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 1 - 1665 (unit:100us) |
| Gemini 335L/336L<br>335Lg/335Le | 1 - 1999 (unit:100us) |
| Gemini 435Le | 0 - 33333 (unit: 1us) |
| Gemini 2 | 0 - 33000 (unit: 1us) |
| Gemini 2L | 0 - 30000 (unit: 1us) |
| Femto Bolt | 1 - 300 (unit:100us) |
| Femto Mega | 1 - 2000 (unit:100us) |
| Femto Mega I | 1 - 1000 (unit:100us) |
| Gemini 345Lg | 10 - 318 (unit:100us) |
| Gemini 345 | 10 - 318 (unit:100us) |

## Color Gain

Category: Color Parameters.
Original HTML lines: 442–455.

Sets the amount of gain applied to the frame if auto-exposure is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0 - 128 (unit: 1/16 db) |
| Gemini 335L/336L<br>335Lg/335Le | 0 - 128 (unit: 1/16 db) |
| Gemini 435Le | 1 - 16 (unit: 1db) |
| Gemini 2 | 1 - 255 (unit:1/16db) |
| Gemini 2L | 1 - 255 (unit:1/16db) |
| Femto Bolt | 0 - 80 (unit: 0.3db) |
| Femto Mega | 1 - 240 (unit: 0.3db) |
| Femto Mega I | 1 - 240 (unit: 0.3db) |
| Gemini 345Lg | 1 - 43 (unit:1db) |
| Gemini 345 | 1 - 43 (unit:1db) |

## Color Brightness

Category: Color Parameters.
Original HTML lines: 456–469.

Sets the amount of brightness applied when auto-exposure is enabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | -64 - 64 |
| Gemini 335L/336L<br>335Lg/335Le | -64 - 64 |
| Gemini 435Le | 0 - 100 |
| Gemini 2 | 1 - 255 |
| Gemini 2L | 1 - 255 |
| Femto Bolt | 1 - 20 |
| Femto Mega | 0 - 128 |
| Femto Mega I | 0 - 128 |
| Gemini 345Lg | -50 - 50 |
| Gemini 345 | -50 - 50 |

## Color Auto White Balance

Category: Color Parameters.
Original HTML lines: 470–483.

Enables or disables the AWB algorithm.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | false: Disable<br>true: Enable |
| Gemini 335L/336L<br>335Lg/335Le | false: Disable<br>true: Enable |
| Gemini 435Le | false: Disable<br>true: Enable |
| Gemini 2 | false: Disable<br>true: Enable |
| Gemini 2L | false: Disable<br>true: Enable |
| Femto Bolt | false: Disable<br>true: Enable |
| Femto Mega | false: Disable<br>true: Enable |
| Femto Mega I | false: Disable<br>true: Enable |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Color White Balance/ K

Category: Color Parameters.
Original HTML lines: 484–497.

Sets the white balance when AWB is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 2800 - 6500 |
| Gemini 335L/336L<br>335Lg/335Le | 2800 - 6500 |
| Gemini 435Le | 0 - 6800 |
| Gemini 2 | 2800 - 6800 |
| Gemini 2L | 2800 - 6800 |
| Femto Bolt | 2000 - 11000 |
| Femto Mega | 2000 - 11000 |
| Femto Mega I | 2000 - 11000 |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Color Sharpness

Category: Color Parameters.
Original HTML lines: 498–511.

Sets the amount of sharpening adjustment applied to the frame.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0 - 100 |
| Gemini 335L/336L<br>335Lg/335Le | 0 - 100 |
| Gemini 435Le | 0 - 100 |
| Gemini 2 | 0 - 255 |
| Gemini 2L | 0 - 255 |
| Femto Bolt | 1 - 40 |
| Femto Mega | 1 - 15 |
| Femto Mega I | 1 - 15 |
| Gemini 345Lg | 0 - 100 |
| Gemini 345 | 0 - 100 |

## Color Gamma

Category: Color Parameters.
Original HTML lines: 512–525.

Adjusts gamma correction applied to image frames. Lower gamma values make the scene appear brighter.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 100 - 500 |
| Gemini 335L/336L<br>335Lg/335Le | 100 - 500 |
| Gemini 435Le | None |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Color Saturation

Category: Color Parameters.
Original HTML lines: 526–539.

Sets the amount of saturation adjustment applied to the frame.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0 - 100 |
| Gemini 335L/336L<br>335Lg/335Le | 0 - 100 |
| Gemini 435Le | 0 - 100 |
| Gemini 2 | 0 - 255 |
| Gemini 2L | 0 - 255 |
| Femto Bolt | 1 - 255 |
| Femto Mega | 1 - 80 |
| Femto Mega I | 1 - 80 |
| Gemini 345Lg | 0 - 100 |
| Gemini 345 | 0 - 100 |

## Color Contrast

Category: Color Parameters.
Original HTML lines: 540–553.

Sets the amount of contrast adjustment applied to the frame.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0 - 100 |
| Gemini 335L/336L<br>335Lg/335Le | 0 - 100 |
| Gemini 435Le | 0 - 100 |
| Gemini 2 | 0 - 255 |
| Gemini 2L | 0 - 255 |
| Femto Bolt | 1 - 99 |
| Femto Mega | 1 - 60 |
| Femto Mega I | 1 - 60 |
| Gemini 345Lg | 0 - 100 |
| Gemini 345 | 0 - 100 |

## Color Hue

Category: Color Parameters.
Original HTML lines: 554–567.

Sets the amount of hue adjustment applied to the frame.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | -180 - 180 |
| Gemini 335L/336L<br>335Lg/335Le | -180 - 180 |
| Gemini 435Le | 0 - 100 |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | -64 - 63 |
| Gemini 345 | -64 - 63 |

## Color Backlight Compensation

Category: Color Parameters.
Original HTML lines: 568–581.

Sets a weighting amount based on brightness to the frame.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0 - 6 |
| Gemini 335L/336L<br>335Lg/335Le | 0 - 6 |
| Gemini 435Le | None |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | 0 - 1 |
| Gemini 345 | 0 - 1 |

## Color Powerline Frequency

Category: Color Parameters.
Original HTML lines: 582–595.

Specified based on the local power line frequency for flicker avoidance.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0: Disable<br>1: 50Hz<br>2: 60Hz<br>3: Auto |
| Gemini 335L/336L<br>335Lg/335Le | 0: Disable<br>1: 50Hz<br>2: 60Hz<br>3: Auto |
| Gemini 435Le | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Gemini 2 | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Gemini 2L | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Femto Bolt | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Femto Mega | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Femto Mega I | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Gemini 345Lg | 0: Disable<br>1: 50Hz<br>2: 60Hz |
| Gemini 345 | 0: Disable<br>1: 50Hz<br>2: 60Hz |

## Denoising Level

Category: Color Parameters.
Original HTML lines: 596–609.

Adjusts the intensity of noise reduction applied to image frames. Higher levels provide smoother images but may reduce fine details.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0: Auto<br>1 - 8 |
| Gemini 335L/336L<br>335Lg/335Le | 0: Auto<br>1 - 8 |
| Gemini 435Le | None |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Laser Switch

Category: Depth Parameters.
Original HTML lines: 618–631.

Enables or disables the laser emitter used for depth sensing.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | None |
| Gemini 335L/336L<br>335Lg/335Le | None |
| Gemini 435Le | false: Disable<br>true: Enable |
| Gemini 2 | false: Disable<br>true: Enable |
| Gemini 2L | false: Disable<br>true: Enable |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | false: Disable<br>true: Enable |
| Gemini 345 | false: Disable<br>true: Enable |

## Depth Mirror

Category: Depth Parameters.
Original HTML lines: 632–645.

Inverts the depth image horizontally.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | true: Mirror<br>false: Normal |
| Gemini 335L/336L<br>335Lg/335Le | true: Mirror<br>false: Normal |
| Gemini 435Le | true: Mirror<br>false: Normal |
| Gemini 2 | true: Mirror<br>false: Normal |
| Gemini 2L | true: Mirror<br>false: Normal |
| Femto Bolt | true: Mirror<br>false: Normal |
| Femto Mega | true: Mirror<br>false: Normal |
| Femto Mega I | true: Mirror<br>false: Normal |
| Gemini 345Lg | true: Mirror<br>false: Normal |
| Gemini 345 | true: Mirror<br>false: Normal |

## Depth Flip

Category: Depth Parameters.
Original HTML lines: 646–659.

Inverts the depth image vertically.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | true: Flip<br>false: Normal |
| Gemini 335L/336L<br>335Lg/335Le | true: Flip<br>false: Normal |
| Gemini 435Le | true: Flip<br>false: Normal |
| Gemini 2 | true: Flip<br>false: Normal |
| Gemini 2L | true: Flip<br>false: Normal |
| Femto Bolt | true: Flip<br>false: Normal |
| Femto Mega | true: Flip<br>false: Normal |
| Femto Mega I | true: Flip<br>false: Normal |
| Gemini 345Lg | true: Flip<br>false: Normal |
| Gemini 345 | true: Flip<br>false: Normal |

## Depth Rotate

Category: Depth Parameters.
Original HTML lines: 660–673.

Rotates the depth image by a specified angle.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 335L/336L<br>335Lg/335Le | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 435Le | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 2 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 2L | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Bolt | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Mega | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Mega I | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 345Lg | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 345 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |

## Depth Auto Exposure Priority

Category: Depth Parameters.
Original HTML lines: 674–687.

When enabled, exposure is prioritized, allowing the frame rate to be reduced

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | false: Disable<br>true: Enable |
| Gemini 335L/336L<br>335Lg/335Le | false: Disable<br>true: Enable |
| Gemini 435Le | false: Disable<br>true: Enable |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Depth Auto Exposure

Category: Depth Parameters.
Original HTML lines: 688–701.

Enables or disables automatic exposure control for the depth camera.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | false: Disable<br>true: Enable |
| Gemini 335L/336L<br>335Lg/335Le | false: Disable<br>true: Enable |
| Gemini 435Le | false: Disable<br>true: Enable |
| Gemini 2 | false: Disable<br>true: Enable |
| Gemini 2L | false: Disable<br>true: Enable |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | false: Disable<br>true: Enable |
| Gemini 345 | false: Disable<br>true: Enable |

## Depth AE Max Exposure

Category: Depth Parameters.
Original HTML lines: 702–715.

Maximum correction value for AE exposure that limits the corresponding frame rate.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | None |
| Gemini 335L/336L<br>335Lg/335Le | None |
| Gemini 435Le | 1 - 199000 |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Depth Exposure

Category: Depth Parameters.
Original HTML lines: 716–729.

Sets the fixed exposure time when depth auto exposure is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 1 - 165000 (unit:1us) |
| Gemini 335L/336L<br>335Lg/335Le | 1 - 199000 (unit:1us) |
| Gemini 435Le | 0 - 199000 (unit: 1us) |
| Gemini 2 | 200 - 5000 (unit:1us) |
| Gemini 2L | 200 - 10000 (unit:1us) |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | 1 - 18000 (unit:1us) |
| Gemini 345 | 1 - 10000 (unit:1us) |

## Depth Gain

Category: Depth Parameters.
Original HTML lines: 730–743.

Adjusts the gain applied to the depth image when auto exposure is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 16 - 248 (unit:1/16 db) |
| Gemini 335L/336L<br>335Lg/335Le | 16 - 248 (unit:1/16 db) |
| Gemini 435Le | 0 - 248 (unit:1db) |
| Gemini 2 | 1000 - 15000 (unit:1/1000db) |
| Gemini 2L | 1000 - 15000 (unit:1/1000db) |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | 1 - 244 (unit:1db) |
| Gemini 345 | 1 - 244 (unit:1db) |

## IR Mirror

Category: IR Parameters.
Original HTML lines: 752–765.

Inverts the infrared image horizontally.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | true: Mirror<br>false: Normal |
| Gemini 335L/336L<br>335Lg/335Le | true: Mirror<br>false: Normal |
| Gemini 435Le | true: Mirror<br>false: Normal |
| Gemini 2 | true: Mirror<br>false: Normal |
| Gemini 2L | true: Mirror<br>false: Normal |
| Femto Bolt | true: Mirror<br>false: Normal |
| Femto Mega | true: Mirror<br>false: Normal |
| Femto Mega I | true: Mirror<br>false: Normal |
| Gemini 345Lg | true: Mirror<br>false: Normal |
| Gemini 345 | true: Mirror<br>false: Normal |

## IR Flip

Category: IR Parameters.
Original HTML lines: 766–779.

Inverts the infrared image vertically.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | true: Flip<br>false: Normal |
| Gemini 335L/336L<br>335Lg/335Le | true: Flip<br>false: Normal |
| Gemini 435Le | true: Flip<br>false: Normal |
| Gemini 2 | true: Flip<br>false: Normal |
| Gemini 2L | true: Flip<br>false: Normal |
| Femto Bolt | true: Flip<br>false: Normal |
| Femto Mega | true: Flip<br>false: Normal |
| Femto Mega I | true: Flip<br>false: Normal |
| Gemini 345Lg | true: Flip<br>false: Normal |
| Gemini 345 | true: Flip<br>false: Normal |

## IR Rotate

Category: IR Parameters.
Original HTML lines: 780–793.

Rotates the infrared image by a specified angle.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 335L/336L<br>335Lg/335Le | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 435Le | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 2 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 2L | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Bolt | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Mega | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Femto Mega I | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 345Lg | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |
| Gemini 345 | 0: 0°<br>1: 90°<br>2: 180°<br>3: 270° |

## IR Auto Exposure

Category: IR Parameters.
Original HTML lines: 794–807.

Enables or disables automatic exposure control for the infrared camera.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | false: Disable<br>true: Enable |
| Gemini 335L/336L<br>335Lg/335Le | false: Disable<br>true: Enable |
| Gemini 435Le | false: Disable<br>true: Enable |
| Gemini 2 | false: Disable<br>true: Enable |
| Gemini 2L | false: Disable<br>true: Enable |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | false: Disable<br>true: Enable |
| Gemini 345 | false: Disable<br>true: Enable |

## IR AE Max Exposure

Category: IR Parameters.
Original HTML lines: 808–821.

Defines the maximum correction value for auto exposure, limiting the corresponding frame rate.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 1 - 166000 (unit:1us) |
| Gemini 335L/336L<br>335Lg/335Le | 1 - 199000 (unit:1us) |
| Gemini 435Le | None |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | None |
| Gemini 345 | None |

## Mean Intensity Set Point

Category: IR Parameters.
Original HTML lines: 822–835.

Defines the target average brightness value that the auto-exposure algorithm attempts to achieve. A higher value results in a brighter image.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 0 - 255 |
| Gemini 335L/336L<br>335Lg/335Le | 0 - 255 |
| Gemini 435Le | 0 - 255 |
| Gemini 2 | None |
| Gemini 2L | None |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | 0 - 255 |
| Gemini 345 | 0 - 255 |

## IR Exposure

Category: IR Parameters.
Original HTML lines: 836–849.

Sets the fixed exposure time when auto exposure is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 1 - 165000 (unit:1us) |
| Gemini 335L/336L<br>335Lg/335Le | 1 - 199000 (unit:1us) |
| Gemini 435Le | 0 - 199000 (unit:1us) |
| Gemini 2 | 200 - 5000 (unit:1us) |
| Gemini 2L | 200 - 10000 (unit:1us) |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | 1 - 18000 (unit:1us) |
| Gemini 345 | 1 - 10000 (unit:1us) |

## IR Gain

Category: IR Parameters.
Original HTML lines: 850–863.

Adjusts the gain applied to the infrared image when auto exposure is disabled.

| Model column (original) | Documented value (not device reading) |
| --- | --- |
| Gemini 335/336 | 16 - 248 (unit:1/16 db) |
| Gemini 335L/336L<br>335Lg/335Le | 16 - 248 (unit:1/16 db) |
| Gemini 435Le | 0 - 248 (unit 1db) |
| Gemini 2 | 1000 - 15000 (unit:1/1000db) |
| Gemini 2L | 1000 - 15000 (unit:1/1000db) |
| Femto Bolt | None |
| Femto Mega | None |
| Femto Mega I | None |
| Gemini 345Lg | 1 - 244 (unit:1db) |
| Gemini 345 | 1 - 244 (unit:1db) |
