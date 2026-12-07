# Versioned Fast DDS transport configuration

Reviewed 2026-11-13. This is a short source note, not a full documentation mirror or a runtime certification.

- [Fast DDS 2.14.7 SHM](https://fast-dds.docs.eprosima.com/en/v2.14.7/fastdds/transport/shared_memory/shared_memory.html): segment capacity and process identity affect shared-memory communication. A segment close to the data size risks loss; mixed privileges can prevent access.
- [Fast DDS 2.14.7 environment variables](https://fast-dds.docs.eprosima.com/en/v2.14.7/fastdds/env_vars/env_vars.html): `FASTRTPS_DEFAULT_PROFILES_FILE` identifies an XML profile. `FASTDDS_BUILTIN_TRANSPORTS` only applies when builtin transports are enabled.
- [rmw_fastrtps 8.4.4 participant.cpp](https://github.com/ros2/rmw_fastrtps/blob/8.4.4/rmw_fastrtps_shared_cpp/src/participant.cpp): the LOCALHOST discovery branch disables builtin transports and appends SHM and UDP descriptors. An XML profile plus a localhost setting does not establish an exclusive transport path.

The [task procedure](../../../knowledge/troubleshooting/ros-data-diagnostics.md#大消息的fast-dds进程配置) provides two bounded local configurations. Their field values are reference inputs; the selected ROS/DDS version, process environment, effective endpoints and actual payload still require verification.
