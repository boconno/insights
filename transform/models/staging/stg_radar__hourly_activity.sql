-- One row per recorded hour, exactly as radar-activity publishes it.
select
    hour_start_utc,
    hour_start_local,
    activity_date,
    local_hour,
    frames,
    lab_frames,
    presence_frames,
    present_frames,
    target_frames,
    skipped_frames
from {{ source('radar', 'fct_hourly_activity') }}
