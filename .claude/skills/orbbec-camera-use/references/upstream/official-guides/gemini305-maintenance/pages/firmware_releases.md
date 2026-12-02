# Gemini 305 firmware release records

Source: [official release page](https://doc.orbbec.com/documentation/Gemini%20305%20Documentation/Firmware%20Release%20of%20Gemini%20305). Page update: 2026-11-02 14:19:19. Captured response is retained as [original HTML](https://doc.orbbec.com/documentation/Gemini%20305%20Documentation/Firmware%20Release%20of%20Gemini%20305); deployment commit is unknown. This is a prepared table reference, not a claim of current device support.

| Firmware | Release date on page | SDK version | Products listed |
|---|---|---|---|
| 1.1.20 | 23-October-26 | 2.10.6 | Gemini 305; Gemini 305g |
| 1.0.70 | 29-April-26 | 2.8.6 | Gemini 305; Gemini 305g |
| 1.0.30 | 1-Jan-26 | 2.7.2 | Gemini 305 |

The page still labels 1.0.30 as Recommended. Its SDK column describes the recommended minimum for full new-feature coverage; the page separately says older SDKs can retain bug fixes and functional improvements. Preserve these distinctions instead of inferring one universal upgrade choice.

Section 3.2 links to the [330 series update instructions](https://www.orbbec.com/docs/g330-update-firmware/), which redirect to the currently hosted 330 guide. A local copy is available at [Update Firmware](../../gemini330-maintenance/pages/update_firmware.md). The link is evidence of the documented update entry, not a separate 305 recovery/ISP specification. Firmware image selection must still match the target product.
