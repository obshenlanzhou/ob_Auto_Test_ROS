# Linux xHCI端点复位：固定修复差异

来源：https://github.com/torvalds/linux/commit/25e531b422dc2ac90cdae3b6e74b5cdeb081440d

仓库：`torvalds/linux`；提交：`25e531b422dc2ac90cdae3b6e74b5cdeb081440d`；读取日期：2026-11-12。

原提交标题：usb: xhci: Make usb_host_endpoint.hcpriv survive endpoint_disable()

作者：Michal Pecio；父提交：`dad6711b9eac38ffe6fc4bebc7c6b7a721692497`。以下是该提交两个文件的原始diff片段，未包含完整内核文件；不证明任何目标厂商内核已采用此修复。

## drivers/usb/host/xhci.c

```diff
@@ -3292,7 +3292,6 @@ static void xhci_endpoint_disable(struct usb_hcd *hcd,
 		xhci_dbg(xhci, "endpoint disable with ep_state 0x%x\n",
 			 ep->ep_state);
 done:
-	host_ep->hcpriv = NULL;
 	spin_unlock_irqrestore(&xhci->lock, flags);
 }
 
```

## include/linux/usb.h

```diff
@@ -54,7 +54,8 @@ struct ep_device;
  * @eusb2_isoc_ep_comp: eUSB2 isoc companion descriptor for this endpoint
  * @urb_list: urbs queued to this endpoint; maintained by usbcore
  * @hcpriv: for use by HCD; typically holds hardware dma queue head (QH)
- *	with one or more transfer descriptors (TDs) per urb
+ *	with one or more transfer descriptors (TDs) per urb; must be preserved
+ *	by core while BW is allocated for the endpoint
  * @ep_dev: ep_device for sysfs info
  * @extra: descriptors following this endpoint in the configuration
  * @extralen: how many bytes of "extra" are valid
```
