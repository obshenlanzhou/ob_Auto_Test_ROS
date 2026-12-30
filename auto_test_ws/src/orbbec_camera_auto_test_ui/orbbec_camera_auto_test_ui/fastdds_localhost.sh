# Sourced in the test shell after the ROS localhost restrictions are set.
# Arguments are the bundled XML path and the selected ROS distro.
case "${RMW_IMPLEMENTATION:-}" in
  ''|rmw_fastrtps_cpp|rmw_fastrtps_dynamic_cpp) ;;
  *) return 0 ;;
esac

# Even an empty override is a user setting. Leave explicit transport choices alone.
if [ -n "${FASTDDS_DEFAULT_PROFILES_FILE+x}${FASTRTPS_DEFAULT_PROFILES_FILE+x}" ] ||
   [ -n "${FASTDDS_ENVIRONMENT_FILE+x}${FASTDDS_BUILTIN_TRANSPORTS+x}" ] ||
   [ -n "${FASTDDS_BUILTIN_TRANSPORTS_OPTIONS+x}${FASTDDS_SHM_TRANSPORT_DISABLED+x}" ] ||
   [ -n "${SKIP_DEFAULT_XML+x}${RMW_FASTRTPS_USE_QOS_FROM_XML+x}" ] ||
   [ -e DEFAULT_FASTDDS_PROFILES.xml ] || [ -e DEFAULT_FASTRTPS_PROFILES.xml ]; then
    return 0
fi

if [ ! -r "$1" ]; then
    echo "[UI] Cannot read Fast DDS localhost profile: $1" >&2
    return 1
fi

export FASTDDS_DEFAULT_PROFILES_FILE="$1"
# Lyrical deprecates the old spelling. Standalone scripts source ROS later,
# so we export both names when their ROS distribution is still unknown.
if [ "$2" != lyrical ]; then
    export FASTRTPS_DEFAULT_PROFILES_FILE="$1"
fi
