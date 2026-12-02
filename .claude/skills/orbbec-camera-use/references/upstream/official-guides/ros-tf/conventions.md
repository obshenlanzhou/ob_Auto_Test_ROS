# ROS frame conventions and static-transform interface

Prepared reference, checked 2026-11-16. The summaries below are editorial paraphrases, not quotations or an upstream document. The coordinate algebra in the linked task guide is derived from its explicit frame definitions.

## Humble static_transform_publisher

Source: [ROS 2 geometry2, static_transform_broadcaster_program.cpp](https://github.com/ros2/geometry2/blob/404b7224d623d614f18fa9738dbf1716403d857e/tf2_ros/src/static_transform_broadcaster_program.cpp), commit `404b7224d623d614f18fa9738dbf1716403d857e` on the Humble branch.

Fetched source SHA256: `9f94616a0a2aa33e20fea562b4c5475a5c770527aab8f548c6999a4e2b973b7d`.

The option map and usage text specify `--frame-id` for the parent and `--child-frame-id` for the child. Translation options are `--x`, `--y`, `--z` in metres; quaternion options are `--qx`, `--qy`, `--qz`, `--qw`. The broadcaster places these values into the corresponding TransformStamped members. Unrecognized leftover arguments cause an error. Message member spelling is not CLI spelling. Check the installed distribution's help before running a command.

## REP 103

Source: [Standard Units of Measure and Coordinate Conventions](https://github.com/ros-infrastructure/rep/blob/11ca24a41f31480dfb9562ba99f2a5b93d3ebda5/rep-0103.rst), commit `11ca24a41f31480dfb9562ba99f2a5b93d3ebda5`.

Fetched source SHA256: `bf397ddcab96cc1d10d8f5893960cb1d5e50154dd96462433a5ac342237a0c20`.

ROS uses right-handed coordinates and SI length units. Relative to a body, the usual axes are X forward, Y left and Z up. A camera's optical convention uses X right, Y down and Z forward. These conventions do not provide a particular camera's mounting pose.

Application and independent coordinate checks: [calibration guide](../../../knowledge/tasks/calibration.md#ros-tf-direction-frame-conventions-and-static-transforms). This note does not assert runtime or camera acceptance.
