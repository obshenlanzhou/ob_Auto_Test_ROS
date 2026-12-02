# 帧所有权、回调与退出

适用固定SDK `f5d59930ccb9a189f200e58fba4e2ae42664792d`和Python绑定`68cdfa181e09f0ddd0f21b77dff29cb3e7a0f0d2`。用于把普通采集流程接入客户工程，尤其是跨回调、线程、队列和保存流程；数据布局另见[图像格式](image-formats.md)与[数据验收](../data-validation.md)。

## 先区分Frame与像素缓冲 / C++ frame ownership and pixel data pointers

For a depth worker running on a background thread, pass an owning frame reference or copy the bytes into application-owned storage. The pixel pointer returned by the frame belongs to that frame. Free only storage that the application allocated. [C++ Frame](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp).

| 接口或对象 | 固定版本行为 | 应用中的责任 |
| --- | --- | --- |
| C的拥有型`ob_frame*` | 创建/取得需要释放的帧后，通过`ob_delete_frame`减少引用；新增独立引用用`ob_frame_add_ref` | 每个拥有的引用恰好释放一次；明确转移给队列还是另加引用，不凭裸指针复制推断引用计数增加 |
| C的`ob_frameset_get_depth_frame`等子帧 | 返回的子帧也要求在不再使用时`ob_delete_frame` | 子帧与FrameSet各自处理释放，不能只释放FrameSet而遗留已取得子帧 |
| C++的`shared_ptr<ob::Frame>`/FrameSet | Frame包装器析构时释放其内部C帧；`as<T>()`检查类型并增加引用后创建对应包装器 | 跨回调保留shared_ptr；不要再次手动删除`getImpl()`，也不要把同一内部指针直接包装成两个各自负责释放的Frame |
| C/C++的`data()`/`ob_frame_get_data()` | 返回帧内缓冲地址，不是独立像素副本 | 使用地址期间保留对应拥有者；不直接释放该地址，不在其他消费者读取时原地修改共享数据 |

### Python 像素副本与指针胶囊 / Python frame pixel copies and pointer capsule lifetime

In the pinned Python binding, `get_data()` copies pixels into a NumPy array. The capsule returned by `get_data_pointer()` does not keep the frame alive. Keep the frame while using the pointer. [Python frame binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp).

| 接口或对象 | 固定版本行为 | 应用中的责任 |
| --- | --- | --- |
| Python的Frame对象 | 绑定持有C++的shared_ptr | 队列保存Frame对象会保留帧引用；单独保存地址则不会自动保留Frame |
| Python的`frame.get_data()` | 分配一维`uint8`数组，然后`memcpy`全部`data_size`字节 | 返回数组是这次调用的数据副本，可单独交给消费者；单位、profile与时间等元信息须另外同时保存 |
| Python的`frame.get_data_pointer()` | 创建名为`frame_data_pointer`的指针胶囊，绑定中没有将Frame作为其拥有者 | 胶囊不是像素数组，也不能独立延长Frame生命期；需要此接口的原生集成必须自行保留Frame并核对长度/格式，普通读取使用`get_data()` |

依据：[Frame.h](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Frame.h)、[Frame.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)、[Python帧绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp)；Python配套SDK的同名Frame头文件经固定提交核对，与本地Frame.hpp逐字节相同，来源关系保留在[清单](../../manifests/sources.json)。这些结论只对应所固定实现，不把另一版本的指针或拷贝行为套过来。

取得像素副本不等于得到完整采集记录。将它与同一帧的流类型、profile、行步长、字节序、深度scale、设备帧号和各时间域一起交付；不要在消费者中从另一帧补这些字段。对该固定Python实现，同一帧多次调用`get_data()`会各分配并复制一次，可保存一次返回值供当前处理路径复用。由数组建立的视图还依赖其数组拥有者；确需独立修改的数据再明确复制，不能把修改numpy副本当作修改相机帧或设备配置。

## 核对原始深度缓冲大小、帧格式及比例 / Verify raw depth buffer size, frame format and scale

在原有消费者保存当前彩色及深度帧时，把原始数据、实际字节数、格式、尺寸、帧号及时间域一起记录。深度另存同一帧的比例和单位。分别报告构建成功、相机取流和独立读回。 [相机数据与产物验收](../data-validation.md)

Read the saved bytes with the recorded layout as a separate check. The saved byte count must match the captured frame's reported payload size (`data_size` in the capture report), obtained from `getDataSize()` in C++ or `get_data_size()` in Python. Use the same frame's scale for its depth samples and preserve raw invalid samples. [C++ Frame size and data](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp) · [Python frame binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp#L56-L59)

## 复制帧与写入字节

### Pixel ownership in C++ and Python

`FrameFactory::createFrameFromOtherFrame` allocates a new pixel buffer. With `should_copy_data=false` the buffer is uninitialized. Fill it before reading pixels. Setting the flag to true copies the original pixels into the new buffer.

`FrameFactory::createFrameFromOtherFrame`、C的`ob_create_frame_from_other_frame`以及Python的`Frame.create_frame_from_other_frame`都要按此版本声明理解：新帧分配新数据缓冲；`should_copy_data=true`复制像素，`false`留下未初始化内容。**false不表示共享源像素**。使用false后必须按目标布局写入完整有效数据再消费；不能把空白/随机缓冲当原帧，也不能据复制了时间字段宣称产生了新曝光。

`copyFrameInfo`/`copy_frame_info`复制的是帧信息及metadata，不是像素复制入口。改变帧的时间字段、profile或metadata只改变应用帧记录，不会同步设备时钟、重新标定相机或改变传感器采样。

### Python Frame.update_data and byte layout

The pinned binding passes a one-dimensional buffer's element count to the SDK as a byte count and ignores strides. Supply contiguous bytes in the target frame's layout and byte order, with exactly the target data size. A non-contiguous uint16 image needs to be packed before `Frame.update_data`; casting each depth value to uint8 would discard precision.

固定Python的`update_data`/`update_metadata`接收一维buffer，但实现使用`buffer_info.size`作为长度，没有按`itemsize`乘成字节数，也未按strides逐元素收集。应用必须传入**连续的一维字节缓冲**（例如bytes或连续uint8），不能直接传uint16/float数组、跨步切片或负步长视图。`update_data`还要求该长度等于目标帧的`get_data_size()`。

准备数据时先确定目标format、stride、字节序和有效位数，再生成相应字节；不能用`astype(uint8)`把深度数值截断来满足长度，也不能只用`nbytes`相等掩盖非连续布局。传入metadata时同样使用正确字节布局，并保留其字段定义；长度符合要求不证明内容语义正确。

使用C/C++外部buffer构造帧的已有工程还须遵循其destroy callback协议：缓冲和回调上下文在Frame持有期间保持有效；不要提前释放，或在自定义销毁回调与调用者两处重复释放。不假定销毁回调发生在应用主线程。此处说明所有权，不交付新的传输或零拷贝实现。

<a id="python-frame-stride"></a>

### Python VideoFrame 行步长与负载大小 / Python VideoFrame row stride and payload size

固定 [VideoFrame 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp#L314-L324)没有公开 `get_stride()`。用 `get_width()`、`get_height()`、`get_format()`、`get_data_size()` 记录布局信息和字节总数。步长取自该数据源的布局描述；只有已知单平面紧排格式时才按宽度和每像素字节数计算，并核对总长。字节总数除以高度无法单独证明步长。压缩或多平面数据按其格式处理。

The pinned Python binding exposes frame geometry, format and payload size. A raw row stride must come from the source layout or a verified tightly packed format. For ROS `Image` the message's `step` defines the stride. [Frame format and size getters](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp#L56-L63) · [ROS image layout](ros2-consumer.md#image与压缩消息)

<a id="callback-shutdown"></a>
<a id="同步等待与回调模式"></a>

<a id="同步等待与回调模式--stop-callback-capture-from-the-control-thread"></a>

## 在控制线程停止采集并释放相机 / Stop callback capture and release the camera from the control thread

Choose either the callback or blocking-wait path for a started Pipeline. Keep callback work short, hand off owned frames or copied data through a bounded queue, and coordinate shutdown from the control path rather than waiting for the callback from inside itself.

首次采集后再次启动仍收不到数据时，先检查旧回调、持有帧的队列和采集线程是否已结束。重开后记录同一设备的新帧。

先选择一种取帧模式。固定[C Pipeline声明](../../upstream/OrbbecSDK_v2/include/libobsensor/h/Pipeline.h)明确：通过`ob_pipeline_start_with_callback`启动后，帧送到回调，不能再同时用`ob_pipeline_wait_for_frameset`取帧。C++和Python使用对应封装，不在同一已启动Pipeline里混用两套消费入口。

Python回调重载是`pipeline.start(config, callback)`，该固定绑定要求config非空；不猜测`start(callback)`或`start(None, callback)`可用。同步路线使用对应`start`与`wait_for_frames`。来源：[Pipeline.hpp](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Pipeline.hpp)、[Python Pipeline绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp)。

C++ Pipeline/Sensor适配器将到达的C帧交给拥有型Frame包装器，再调用应用回调。保留回调参数的shared_ptr才能在回调后继续访问；只保存`data()`地址没有持有该对象。C应用同样须明确将本次拥有的帧引用移交消费者，或为另一个独立使用者增加引用；不能在回调结尾释放最后一个引用后让队列继续使用旧地址。

Python回调进入解释器时取得GIL，不代表回调一定在主线程，也不代表所有SDK操作和应用状态已串行。固定`stop`/等待绑定在调用期间释放GIL，不能把GIL当作Pipeline、队列和控制状态的互斥机制。所有语言的回调都应尽快完成身份/元信息记录和有界投递；异常在应用边界捕获并报告给控制路径，避免跨C边界抛出异常或静默丢掉失败。

<a id="队列背压与正常收尾"></a>

## 回调与慢消费者间的帧所有权 / Frame ownership in a bounded callback queue

C++ 队列项持有该帧的共享引用，消费者用完像素后再释放。Python 可以把 `get_data()` 的数组副本与元信息一起入队；交接原生指针时队列项还须持有原 Frame。实现依据见 [C++ 帧对象](../../upstream/OrbbecSDK_v2/include/libobsensor/hpp/Frame.hpp)和 [Python Frame 绑定](../../upstream/pyorbbecsdk/src/pyorbbecsdk/frame.cpp)。

For the pinned C++ SDK, a frame’s data pointer is owned by the frame: retain the owning `shared_ptr` while another thread uses that address, and do not free the address directly. In the pinned Python binding, `get_data()` copies the pixels, while the pointer capsule does not keep the Frame alive. Preserve the matching profile, scale and timestamps with either form.

Set the queue capacity and choose what happens when it fills. Count accepted, processed and dropped frames separately, record the peak queue size, and drain or discard pending work according to that policy before releasing its buffers.

使用队列交接Frame或已复制负载，两者明确区分。队列项保留流身份和需要的元信息；多流请求不能只覆盖一个“最新帧”槽位后宣称全部数据都处理过。容量按每帧大小、流数、允许延迟与内存预算确定，不无限持有Frame或数据副本。

队列满时明确丢最旧、丢最新或有界阻塞策略，并分别计数。长时间阻塞SDK回调可能影响上游供帧；消费者慢时要记录原因，不把应用主动丢弃算成相机或USB丢帧。持续积压也不能靠无上限加队列解决。吞吐与时序统计见[流证据](stream-evidence.md)。

退出由拥有Pipeline/Sensor的控制路径协调：阻止新工作与重开请求，停止生产并处理在途回调，按约定排空或丢弃队列，等待消费者完成，再关闭输出和释放持有的帧/对象。不要持有回调需要的锁等待stop/join；不要在回调中等待自身结束。实际线程和注销顺序按[生命周期与恢复](hotplug-recovery.md)处理，等待超时保留未完成状态，不释放仍被工作线程使用的资源。

<a id="python-pipeline-restart"></a>

### 确认 Python Pipeline 停止并重开 / Check Python Pipeline stop and restart

首次采集有数据，但同一 Python Pipeline 停启后持续等帧超时，先保存 `stop()` 的 stderr，并保留首次采集与同对象重开各自的实际帧和时间戳。持续失败时让程序有界退出并报告失败状态。独立新进程的表现另行验证，按[逐轮验证停止与重开](capture.md#verify-reopened-streams)保存结果。

In the pinned [Python binding](../../upstream/pyorbbecsdk/src/pyorbbecsdk/pipeline.cpp), `Pipeline.stop()` catches SDK and standard exceptions and prints an error to stderr. Capture stderr. After stopping and releasing the resources owned by the run, exercise the required restart path and check for fresh frame data. A normal return alone leaves the stop outcome uncertain.

固定Python `Pipeline.stop()`实现会捕获SDK/标准异常、向stderr打印错误后返回；内部成功状态只在底层stop返回后更新。**没有Python异常、返回None或执行了del都不足以证明停止成功**。保留错误日志及本任务的线程/队列/输出状态，后续运行阶段检查再次获得目标数据；不要调用未公开的`is_started_`字段猜测结果，也不依赖垃圾回收时机完成确定性的设备收尾。
