from pprint import pformat
import os
import base64
import urllib.parse
import urllib.request
from io import BytesIO
from datetime import datetime, timezone, timedelta
import json
import math
import re

import visitor_alert
from presign import stable_expires

try:
    import boto3
    BOTO3_AVAILABLE = True
except ImportError:
    BOTO3_AVAILABLE = False

GARDENCAM_BUCKET = "gardencam-berrylands-eu-west-1"
GARDENCAM_REGION = "eu-west-1"
STARCAM_BUCKET = "starcam-berrylands-eu-west-1"
# Unified astro deliverables (unify-cameras): <camera>/nights/<date>/...
ASTRO_BUCKET = "astro-berrylands-eu-west-1"

# astrocam's (and eclipticam's, also an IMX708) black level is 64 ADU (measured 64.3 +/- 0.1 from occluded trees
# and roofline, 2026-09-25). The pipeline's published "stops" subtract 50, so
# they are re-based here: stops50 = log2(mean - 50) -> log2(mean - 64). A
# manifest entry that carries its own "black_level" is trusted as is, so this
# switches itself off once the pipeline re-bases at source.
ASTRO_BLACK = {"astrocam": 64.0, "eclipticam": 64.0, "eclipticam-hq16": 256.0,
               "firstscope": 256.0, "xoverpi": 256.0}
PIPELINE_PEDESTAL = 50.0
# hq16 is 12-bit: the pipeline's chart floor is 200, not 50 (camera.json pedestal)
PIPELINE_PEDESTAL_BY = {"eclipticam-hq16": 200.0, "firstscope": 200.0,
                        "xoverpi": 200.0}


def _rebase_stops(camera, stops, entry=None):
    black = ASTRO_BLACK.get(camera)
    if black is None or stops is None or (entry or {}).get("black_level"):
        return stops
    import math as _m
    above = 2.0 ** float(stops) + PIPELINE_PEDESTAL_BY.get(camera, PIPELINE_PEDESTAL) - black
    return round(_m.log2(max(above, 0.5)), 2)
GARDENCAM_PARAMETER_NAME = "/berrylands/gardencam/password"
GARDENCAM_PASSWORD = None
GARDENCAM_EARLIEST_IMAGE = "2026-01-19"  # First image: garden_20260119_185439.jpg
TFL_PARAMETER_NAME = "/berrylands/tfl/api-key"
TFL_API_KEY = None
DYNAMODB_TABLE = "cv-access-logs"

# Memspeed configuration - uses same bucket with memspeed/ prefix
MEMSPEED_PREFIX = "memspeed/"
MEMSPEED_RESULTS_PREFIX = "memspeed/results/"
MEMSPEED_DOWNLOADS_PREFIX = "memspeed/downloads/"

# Red tick favicon assets (SVG vector, transparent PNG, genuine Windows ICO)
_LAMBDA_DIR = os.path.dirname(os.path.abspath(__file__))

def _load_asset_b64(filename):
    for candidate in (os.path.join(_LAMBDA_DIR, filename), filename):
        try:
            with open(candidate, "rb") as _f:
                return base64.b64encode(_f.read()).decode("ascii")
        except Exception:
            continue
    return ""

FAVICON_ICO_B64 = _load_asset_b64("favicon.ico")
FAVICON_PNG_B64 = _load_asset_b64("favicon.png") or _load_asset_b64("tick.png")

FAVICON_SVG = '<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 40 40"><path d="M8 20 L16 28 L32 10" fill="none" stroke="#FF3B30" stroke-width="5" stroke-linecap="round" stroke-linejoin="round"/></svg>'
FAVICON_SVG_B64 = base64.b64encode(FAVICON_SVG.encode("utf-8")).decode("ascii")

FAVICON_TAGS = f'''<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,{FAVICON_SVG_B64}">
<link rel="icon" type="image/png" sizes="32x32" href="/favicon.png">
<link rel="icon" type="image/svg+xml" href="/favicon.svg">
<link rel="shortcut icon" href="/favicon.ico">
<link rel="apple-touch-icon" href="/favicon.png">'''

# Shared iOS theme CSS + JS: included in every page's <head>
THEME_CSS_JS = FAVICON_TAGS + '''\n<script>
(function(){
  var s=localStorage.getItem('theme');
  var p=window.matchMedia('(prefers-color-scheme:dark)').matches;
  document.documentElement.setAttribute('data-theme',s||(p?'dark':'light'));
})();
</script>
<style>
:root{font-size:21px;--bg:#000000;--card-bg:#161616;--text:#E0E0E0;--text-secondary:#8E8E93;--accent:#007AFF;--divider:#2C2C2E;--error:#FF3B30;--warning:#FF9500;--font:-apple-system,'SF Pro Display','Inter','Roboto',sans-serif;}
:root[data-theme="light"]{--bg:#F2F2F7;--card-bg:#FFFFFF;--text:#000000;--text-secondary:#48484A;--accent:#007AFF;--divider:#C6C6C8;--error:#FF3B30;--warning:#FF9500;}
#settings-btn{position:fixed;top:0.8rem;right:0.8rem;background:none;border:none;color:var(--text-secondary);font-size:1.2rem;cursor:pointer;z-index:10000;font-family:var(--font);padding:0.3rem;line-height:1;letter-spacing:2px;opacity:0.5;}
#settings-btn:hover{opacity:1;}
#settings-menu{display:none;position:fixed;top:2.4rem;right:0.8rem;background:var(--card-bg);border:1px solid var(--divider);border-radius:10px;padding:0.3rem 0;z-index:10000;min-width:160px;font-family:var(--font);box-shadow:0 4px 12px rgba(0,0,0,0.3);}
#settings-menu.open{display:block;}
.settings-item{display:flex;justify-content:space-between;align-items:center;padding:0.5rem 0.8rem;font-size:0.8rem;color:var(--text);cursor:pointer;white-space:nowrap;}
.settings-item:hover{background:var(--divider);}
.settings-item .check{color:var(--accent);font-size:0.7rem;width:1.2rem;text-align:center;}
</style>
<script>
document.addEventListener('DOMContentLoaded',function(){
  var btn=document.createElement('button');
  btn.id='settings-btn';
  btn.textContent='\u22EF';
  btn.title='Settings';
  var menu=document.createElement('div');
  menu.id='settings-menu';
  // Theme toggle
  var themeItem=document.createElement('div');
  themeItem.className='settings-item';
  var themeLabel=document.createElement('span');
  var themeCheck=document.createElement('span');
  themeCheck.className='check';
  function updateThemeItem(){
    var t=document.documentElement.getAttribute('data-theme');
    themeLabel.textContent=t==='dark'?'Light mode':'Dark mode';
    themeCheck.textContent='';
  }
  updateThemeItem();
  themeItem.appendChild(themeLabel);
  themeItem.appendChild(themeCheck);
  themeItem.onclick=function(e){
    e.stopPropagation();
    var c=document.documentElement.getAttribute('data-theme');
    var n=c==='dark'?'light':'dark';
    document.documentElement.setAttribute('data-theme',n);
    localStorage.setItem('theme',n);
    updateThemeItem();
  };
  menu.appendChild(themeItem);
  // Allow pages to add items
  window._settingsMenu=menu;
  btn.onclick=function(e){e.stopPropagation();menu.classList.toggle('open');};
  document.addEventListener('click',function(){menu.classList.remove('open');});
  document.body.appendChild(btn);
  document.body.appendChild(menu);
});
</script>'''


def format_to_sigfigs(value, sigfigs=3):
    """
    Format a number to specified significant figures, rounding up.

    Args:
        value: The number to format (can be int, float, or Decimal)
        sigfigs: Number of significant figures (default: 3)

    Returns:
        Formatted number as int or float
    """
    # Convert to float (handles Decimal from DynamoDB)
    value = float(value)

    if value == 0:
        return 0

    # Calculate the order of magnitude
    magnitude = math.floor(math.log10(abs(value)))

    # Calculate the scaling factor
    scale = 10 ** (magnitude - sigfigs + 1)

    # Round up using ceiling
    rounded = math.ceil(value / scale) * scale

    # Round to eliminate floating point precision errors
    # Use enough decimal places to preserve significant figures
    decimal_places = max(0, sigfigs - magnitude - 1)
    rounded = round(rounded, decimal_places)

    # Return as int if it's a whole number, otherwise float
    return int(rounded) if rounded == int(rounded) else rounded


_SSM_CLIENTS = {}


def ssm_client(region=None):
    """Cached SSM client, one per region: the sibling of s3_client().

    Same lesson, different service: boto3.client() costs ~0.14s (fresh
    Session, re-parse of the service model), and this module used to build
    one per parameter. Four parameters at import time meant four clients on
    every cold start, before a single byte of the page was rendered.
    """
    region = region or GARDENCAM_REGION
    client = _SSM_CLIENTS.get(region)
    if client is None:
        client = boto3.client('ssm', region_name=region)
        _SSM_CLIENTS[region] = client
    return client


def _coerce_parameter_value(value):
    """Unwrap a parameter that stores JSON around the secret we actually want."""
    try:
        data = json.loads(value)
    except json.JSONDecodeError:
        return value  # plain string
    if isinstance(data, dict):
        return data.get('password') or data.get('api_key') or None
    return value


def get_parameters(parameter_names):
    """Fetch several parameters in ONE API call. Returns {name: value}.

    SSM's GetParameters takes up to 10 names per call, so the cold-start set
    is one round trip rather than one per secret. Names that don't exist (or
    that the role can't read) are simply absent from the result: callers
    already treat a missing secret as "feature unavailable", so this keeps
    the same failure shape as the old per-parameter version.
    """
    if not BOTO3_AVAILABLE:
        print(f"WARNING: boto3 not available. Cannot retrieve parameters: {parameter_names}")
        return {}

    names = list(parameter_names)
    out = {}
    try:
        client = ssm_client()
        for batch_start in range(0, len(names), 10):  # GetParameters caps at 10
            batch = names[batch_start:batch_start + 10]
            response = client.get_parameters(Names=batch, WithDecryption=True)
            for param in response.get('Parameters', []):
                out[param['Name']] = _coerce_parameter_value(param['Value'])
            for missing in response.get('InvalidParameters', []):
                print(f"WARNING: parameter not found or not readable: {missing}")
    except Exception as e:
        print(f"ERROR: Failed to retrieve parameters {names}: {str(e)}")
    return out


def get_parameter(parameter_name):
    """Retrieve a single parameter. Prefer get_parameters() for several at once."""
    if not BOTO3_AVAILABLE:
        print(f"WARNING: boto3 not available. Cannot retrieve parameter: {parameter_name}")
        return None
    try:
        response = ssm_client().get_parameter(Name=parameter_name, WithDecryption=True)
        return _coerce_parameter_value(response['Parameter']['Value'])
    except Exception as e:
        print(f"ERROR: Failed to retrieve parameter {parameter_name}: {str(e)}")
        return None


# Parameter names. Constants first, so the fetch below can take them all at once.
SRFCPLUS_COOKIE_PARAM = '/srfcplus/session_cookie'

# glacier-app: private archive contents page. Everything is private by
# default (glacier-app DESIGN.md): Basic Auth in front of the whole route.
GLACIER_PARAMETER_NAME = "/glacier-app/page-password"
GLACIER_BUCKET = "glacier-app-archive"
GLACIER_REGION = "eu-west-2"
GLACIER_PREFIX = "users/peter/"

# calendaralarm webapp: Basic Auth in front of the whole /calendaralarm route.
CALENDARALARM_PARAMETER_NAME = "/calendaralarm/page-password"

# Initialize parameters from Parameter Store on cold start (FREE!).
# ONE GetParameters call for all four; this used to be four get_parameter()
# calls, each building its own boto3 client (~0.14s apiece) and making its
# own round trip, on every cold start of every route including /robots.txt.
_COLD_START_PARAMS = get_parameters([
    GARDENCAM_PARAMETER_NAME,
    GLACIER_PARAMETER_NAME,
    CALENDARALARM_PARAMETER_NAME,
    TFL_PARAMETER_NAME,
])

GARDENCAM_PASSWORD = _COLD_START_PARAMS.get(GARDENCAM_PARAMETER_NAME)
if not GARDENCAM_PASSWORD:
    print(f"WARNING: Could not retrieve password from Parameter Store ({GARDENCAM_PARAMETER_NAME}). Gardencam will be inaccessible.")

GLACIER_PASSWORD = _COLD_START_PARAMS.get(GLACIER_PARAMETER_NAME)
if not GLACIER_PASSWORD:
    print(f"WARNING: Could not retrieve {GLACIER_PARAMETER_NAME}. /glacier will be inaccessible.")

CALENDARALARM_PASSWORD = _COLD_START_PARAMS.get(CALENDARALARM_PARAMETER_NAME)
if not CALENDARALARM_PASSWORD:
    print(f"WARNING: Could not retrieve {CALENDARALARM_PARAMETER_NAME}. /calendaralarm will be inaccessible.")

TFL_API_KEY = _COLD_START_PARAMS.get(TFL_PARAMETER_NAME)
if TFL_API_KEY:
    print("TfL API key loaded from Parameter Store (FREE!)")
else:
    print("WARNING: No TfL API key found. Using unauthenticated access (rate limited).")


def check_basic_auth(event, required_password):
    """Check HTTP Basic Authentication. Returns True if authorized, False otherwise."""
    headers = event.get('headers', {})

    # API Gateway may lowercase headers, so check both cases
    auth_header = headers.get('Authorization') or headers.get('authorization', '')

    if not auth_header.startswith('Basic '):
        return False

    try:
        # Decode base64 credentials
        encoded_credentials = auth_header[6:]  # Remove 'Basic ' prefix
        decoded = base64.b64decode(encoded_credentials).decode('utf-8')
        username, password = decoded.split(':', 1)

        # Check password (username can be anything)
        return password == required_password
    except (ValueError, UnicodeDecodeError):
        return False


_DYNAMODB_RESOURCES = {}


def dynamodb_resource(region=None):
    """Cached DynamoDB resource, one per region: sibling of s3_client().

    Same lesson a third time: boto3.resource() builds a fresh Session and
    re-parses the service model, and log_connection built one on EVERY
    invocation. That is the one call on the site's hottest path, so it was
    the most expensive instance of the mistake s3_client() already fixed.
    """
    region = region or GARDENCAM_REGION
    resource = _DYNAMODB_RESOURCES.get(region)
    if resource is None:
        resource = boto3.resource('dynamodb', region_name=region)
        _DYNAMODB_RESOURCES[region] = resource
    return resource


def log_connection(event, context):
    """Log connection details to DynamoDB.

    Called AFTER routing, and not at all for static assets or unclaimed
    paths: see _UNLOGGED_ROUTES. CloudWatch still gets an access line for
    every request via _access_log(), so nothing becomes invisible; this
    only decides which requests are worth a billed DynamoDB write.
    """
    if not BOTO3_AVAILABLE:
        return

    try:
        table = dynamodb_resource().Table(DYNAMODB_TABLE)

        headers = event.get('headers', {})
        timestamp = datetime.utcnow().isoformat()

        # Get user agent (check both cases due to API Gateway)
        user_agent = headers.get('User-Agent') or headers.get('user-agent', 'Unknown')

        item = {
            'timestamp': timestamp,
            'request_id': context.aws_request_id,
            'path': event.get('path', ''),
            'ip': headers.get('X-Forwarded-For', 'Unknown'),
            'user_agent': user_agent,
            'referer': headers.get('referer') or headers.get('Referer', ''),
            'stage': event.get('requestContext', {}).get('stage', ''),
            'host': headers.get('Host', ''),
            'ttl': int((datetime.utcnow() + timedelta(days=30)).timestamp())
        }

        table.put_item(Item=item)
    except Exception as e:
        print(f"Failed to log connection: {str(e)}")


def log_execution_metrics(context, duration_ms, path='', ip='', user_agent=''):
    """Log Lambda execution metrics to DynamoDB with IP and User-Agent."""
    if not BOTO3_AVAILABLE:
        return

    try:
        from decimal import Decimal
        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('lambda-execution-logs')

        timestamp = datetime.utcnow().isoformat()
        function_name = context.function_name

        # Calculate estimated cost (pricing as of 2024)
        # Memory: $0.0000166667 per GB-second
        # Requests: $0.20 per 1M requests
        memory_gb = Decimal(str(context.memory_limit_in_mb)) / Decimal('1024')
        duration_seconds = Decimal(str(duration_ms)) / Decimal('1000')
        memory_cost = memory_gb * duration_seconds * Decimal('0.0000166667')
        request_cost = Decimal('0.0000002')  # $0.20 per 1M requests
        total_cost = memory_cost + request_cost

        item = {
            'function_name': function_name,
            'timestamp': timestamp,
            'request_id': context.aws_request_id,
            'duration_ms': Decimal(str(duration_ms)),
            'memory_limit_mb': Decimal(str(context.memory_limit_in_mb)),
            'path': path,
            'estimated_cost_usd': total_cost,
            'ip_address': ip,
            'user_agent': user_agent,
            'ttl': int((datetime.utcnow() + timedelta(days=30)).timestamp())
        }

        table.put_item(Item=item)
    except Exception as e:
        print(f"Failed to log execution metrics: {str(e)}")


def parse_timestamp_from_key(key):
    """Extract UTC timestamp from filename and convert to Europe/London local time.

    Filenames prior to 2026-04-11 were written in local time; newer ones are UTC.
    We apply BST conversion to all: for old files this double-counts during BST,
    but new files will be correct. Old images scroll off within days.
    """
    try:
        filename_parts = key.replace('.jpg', '').split('_')
        if len(filename_parts) >= 3:
            date_str = filename_parts[1]
            time_str = filename_parts[2]
            utc_dt = datetime(
                int(date_str[:4]), int(date_str[4:6]), int(date_str[6:8]),
                int(time_str[:2]), int(time_str[2:4]), int(time_str[4:6]),
                tzinfo=timezone.utc
            )
            try:
                from zoneinfo import ZoneInfo
                local_dt = utc_dt.astimezone(ZoneInfo('Europe/London'))
            except Exception:
                from datetime import timedelta
                year = utc_dt.year
                # Last Sunday in March at 01:00 UTC
                mar31 = datetime(year, 3, 31, 1, tzinfo=timezone.utc)
                bst_start = mar31 - timedelta(days=(mar31.weekday() + 1) % 7)
                # Last Sunday in October at 01:00 UTC
                oct31 = datetime(year, 10, 31, 1, tzinfo=timezone.utc)
                bst_end = oct31 - timedelta(days=(oct31.weekday() + 1) % 7)
                offset = timedelta(hours=1) if bst_start <= utc_dt < bst_end else timedelta(0)
                local_dt = utc_dt + offset
            return local_dt.strftime('%Y-%m-%d %H:%M:%S')
    except Exception:
        pass
    return None


_S3_CLIENTS = {}


def s3_client(region=None):
    """Cached S3 client, one per region, reused across warm invocations.

    boto3.client() costs ~0.14s on a 128MB Lambda (it builds a fresh Session
    and re-parses botocore's ~700KB s3 service model). Pages that presign a
    URL per item paid that per item: the astrocam calendar's 70 nights cost
    ~10s of pure client construction. Presigning itself is local crypto and
    effectively free once the client exists.
    """
    region = region or GARDENCAM_REGION
    client = _S3_CLIENTS.get(region)
    if client is None:
        client = boto3.client("s3", region_name=region)
        _S3_CLIENTS[region] = client
    return client


def get_presigned_url(key, expires_in=3600, bucket=None):
    """Generate presigned URL for a specific S3 key."""
    if not BOTO3_AVAILABLE:
        return None
    s3 = s3_client()
    return s3.generate_presigned_url(
        'get_object',
        Params={'Bucket': bucket or GARDENCAM_BUCKET, 'Key': key},
        ExpiresIn=stable_expires(expires_in)
    )


def get_images_for_date(date_str):
    """Get gardencam images for a specific date (YYYY-MM-DD).

    Uses S3 prefix filtering for efficiency - only fetches ~240 images instead of all 2,876.
    """
    if not BOTO3_AVAILABLE:
        return []

    # Convert date to S3 prefix: 2026-02-15 → garden_20260215
    date_prefix = f"garden_{date_str.replace('-', '')}"

    s3 = s3_client()

    try:
        response = s3.list_objects_v2(
            Bucket=GARDENCAM_BUCKET,
            Prefix=date_prefix,
            MaxKeys=1000  # One day shouldn't have more than 240 images
        )

        if "Contents" not in response:
            return []

        # Convert to standard format with timestamps
        images = []
        for obj in response["Contents"]:
            key = obj["Key"]
            # Skip thumbnails
            if key.startswith('thumb_'):
                continue

            # Extract timestamp from filename: garden_20260215_123456.jpg
            try:
                parts = key.replace('.jpg', '').split('_')
                date_part = parts[1]  # 20260215
                time_part = parts[2]  # 123456

                # Format: YYYY-MM-DD HH:MM:SS
                timestamp = f"{date_part[:4]}-{date_part[4:6]}-{date_part[6:8]} {time_part[:2]}:{time_part[2:4]}:{time_part[4:6]}"

                images.append({
                    'key': key,
                    'timestamp': timestamp,
                    'LastModified': obj['LastModified']
                })
            except:
                pass

        # Sort by timestamp descending
        images.sort(key=lambda x: x['timestamp'], reverse=True)
        return images

    except Exception as e:
        print(f"Error fetching images for date {date_str}: {e}")
        return []


def generate_week_list():
    """Generate list of weeks from GARDENCAM_EARLIEST_IMAGE to today.

    Returns list of week strings in format "2026-W07 (Feb 09-Feb 15)" in reverse chronological order.
    Uses NO S3 queries - purely deterministic date arithmetic.
    """
    from datetime import datetime, timedelta

    # Parse earliest image date
    start_date = datetime.strptime(GARDENCAM_EARLIEST_IMAGE, '%Y-%m-%d')
    end_date = datetime.now()

    weeks = []
    current = end_date

    # Walk backwards from today to start, week by week
    while current >= start_date:
        iso_year, iso_week, iso_weekday = current.isocalendar()

        # Calculate Monday of this week
        days_since_monday = iso_weekday - 1
        monday = current - timedelta(days=days_since_monday)
        sunday = monday + timedelta(days=6)

        # Format: "2026-W07 (Feb 09-Feb 15)"
        week_str = f"{iso_year}-W{iso_week:02d} ({monday.strftime('%b %d')}-{sunday.strftime('%b %d')})"

        if week_str not in weeks:  # Avoid duplicates when scanning
            weeks.append(week_str)

        # Move to previous week
        current = monday - timedelta(days=1)

    return weeks


def get_days_in_week(week_str):
    """Get list of days in a week without loading any images.

    Args:
        week_str: Week string like "2026-W07 (Feb 09-Feb 15)"

    Returns list of day strings in format "2026-02-15 (Sunday)" - NO S3 queries.
    """
    from datetime import datetime, timedelta

    try:
        # Parse week string: "2026-W07 (Feb 09-Feb 15)" → extract dates
        parts = week_str.split(' ')
        year_week = parts[0]  # "2026-W07"
        year = int(year_week.split('-')[0])
        week_num = int(year_week.split('-W')[1])

        # Find Monday of this ISO week
        jan4 = datetime(year, 1, 4)
        week1_monday = jan4 - timedelta(days=jan4.weekday())
        target_monday = week1_monday + timedelta(weeks=week_num - 1)

        # Generate all 7 days (Monday to Sunday)
        days = []
        for day_offset in range(7):
            date = target_monday + timedelta(days=day_offset)
            day_str = date.strftime('%Y-%m-%d (%A)')  # "2026-02-15 (Sunday)"
            days.append(day_str)

        return days

    except Exception as e:
        print(f"Error generating days for week {week_str}: {e}")
        return []


def get_all_gardencam_images(max_keys=None):
    """Get all gardencam images from S3.

    Args:
        max_keys: If provided, only return the N most recent images
    """
    if not BOTO3_AVAILABLE:
        return []
    s3 = s3_client()

    # Optimization: S3 returns objects in alphabetical order
    # Since our keys are garden_YYYYMMDD_HHMMSS.jpg, alphabetical = chronological
    # We can fetch in reverse by starting from a recent date prefix

    if max_keys and max_keys < 100:
        # Fast path: fetch recent pages only
        # Start from current date and work backwards
        all_objects = []

        # Try last 60 days worth of prefixes
        for days_ago in range(60):
            date = datetime.utcnow() - timedelta(days=days_ago)
            date_prefix = f"garden_{date.strftime('%Y%m%d')}"

            try:
                response = s3.list_objects_v2(
                    Bucket=GARDENCAM_BUCKET,
                    Prefix=date_prefix,
                    MaxKeys=200  # Should cover a full day
                )
                if "Contents" in response:
                    all_objects.extend(response["Contents"])

                # If we have enough, stop searching
                if len(all_objects) >= max_keys * 2:
                    break
            except:
                pass

        # If fast path found nothing, fall back to full scan
        if not all_objects:
            paginator = s3.get_paginator('list_objects_v2')
            pages = paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix='garden_')
            for page in pages:
                if "Contents" in page:
                    all_objects.extend(page["Contents"])
    else:
        # Full scan for large requests or galleries
        paginator = s3.get_paginator('list_objects_v2')
        pages = paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix='garden_')

        all_objects = []
        for page in pages:
            if "Contents" in page:
                all_objects.extend(page["Contents"])

    if not all_objects:
        return []

    # Sort by Key (filename contains timestamp), newest first
    objects = sorted(all_objects, key=lambda x: x["Key"], reverse=True)
    images = []

    for obj in objects:
        key = obj["Key"]
        # Only include .jpg files
        if not key.endswith('.jpg'):
            continue

        timestamp = parse_timestamp_from_key(key) or obj["LastModified"].strftime("%Y-%m-%d %H:%M:%S")

        images.append({
            'key': key,
            'timestamp': timestamp,
            'last_modified': obj["LastModified"]
        })

        # If we have a limit and reached it, stop
        if max_keys and len(images) >= max_keys:
            break

    return images


def get_image_dimensions(s3_client, key):
    """Get image dimensions from S3 object."""
    try:
        from PIL import Image
        from io import BytesIO

        response = s3_client.get_object(Bucket=GARDENCAM_BUCKET, Key=key)
        img = Image.open(BytesIO(response['Body'].read()))
        return img.size  # Returns (width, height)
    except:
        return None


def get_latest_gardencam_images(count=3):
    """Get presigned URLs for the latest N images from S3.

    Optimized version that only fetches what's needed and uses thumbnails.
    Fetches in batches until we have enough displayable images.
    """
    if not BOTO3_AVAILABLE:
        return []

    import time
    t0 = time.time()

    # Fetch images in increasing batch sizes until we have enough displayable ones
    # This handles cases where many images are filtered out
    batch_sizes = [50, 100, 200, 500, 1000]
    images = []
    all_images = []

    s3 = s3_client()

    for batch_size in batch_sizes:
        # Fetch images up to this batch size
        t_fetch = time.time()
        all_images = get_all_gardencam_images(max_keys=batch_size)
        print(f"[TIMING] get_all_gardencam_images({batch_size}) took {(time.time()-t_fetch)*1000:.0f}ms, returned {len(all_images)} images")

        # Process and filter images
        t1 = time.time()
        images = []

        for img in all_images:
            # Fetch stats for this image first to check if it should be displayed
            stats = get_image_stats_by_filename(img['key'])

            # Skip images that don't meet display criteria
            if not should_display_image(stats):
                continue

            # Use thumbnail for display (they're pre-generated by gardencam.py)
            # Trust that thumbnails exist - they're created automatically now
            thumb_key = f"thumb_800px_{img['key']}"
            display_url = get_presigned_url(thumb_key)

            # Full-res URL for click-through
            full_url = get_presigned_url(img['key'])

            # Skip resolution lookup - not worth 600ms per page load for cosmetic info
            # Users can see resolution when clicking through to full image

            stats_display = format_stats_for_display(stats)

            images.append({
                'url': display_url,
                'full_url': full_url,
                'timestamp': img['timestamp'],
                'key': img['key'],
                'resolution': '',  # Skipped for performance
                'stats_display': stats_display
            })

            # Stop once we have enough displayable images
            if len(images) >= count:
                break

        print(f"[TIMING] Filtering and URL generation took {(time.time()-t1)*1000:.0f}ms, got {len(images)}/{count} displayable")

        # If we have enough displayable images, we're done
        if len(images) >= count:
            break

        # If we fetched fewer images than requested, we've hit the end of available images
        if len(all_images) < batch_size:
            print(f"[INFO] Only {len(all_images)} images available, {len(images)} displayable")
            break

    print(f"[TIMING] Total get_latest_gardencam_images: {(time.time()-t0)*1000:.0f}ms")

    return images


# ── Springcam ─────────────────────────────────────────────────────────────────

SPRINGCAM_PREFIX = "springcam/"
SPRINGCAM_KEY_PREFIX = "springcam/spring_"


def springcam_thumb_key(key):
    """Convert a springcam image key to its thumbnail key.

    e.g. springcam/spring_20260304_120000.jpg
      -> springcam/thumb_spring_20260304_120000.jpg
    """
    folder, _, basename = key.rpartition('/')
    return f"{folder}/thumb_800px_{basename}"


def get_latest_springcam_images(count=3):
    """Get presigned URLs for the latest N springcam images from S3."""
    if not BOTO3_AVAILABLE:
        return []

    import time
    t0 = time.time()
    all_objects = find_latest_objects('springcam', count * 2)

    if not all_objects:
        return []

    objects = sorted(
        [o for o in all_objects if o["Key"].endswith('.jpg')],
        key=lambda x: x["Key"], reverse=True
    )

    images = []
    for obj in objects[:count * 4]:  # a little extra to allow for misses
        key = obj["Key"]
        thumb_key = springcam_thumb_key(key)
        timestamp = parse_timestamp_from_key(key) or obj["LastModified"].strftime("%Y-%m-%d %H:%M:%S")
        images.append({
            'url': get_presigned_url(thumb_key),
            'full_url': get_presigned_url(key),
            'timestamp': timestamp,
            'key': key,
        })
        if len(images) >= count:
            break

    print(f"[TIMING] get_latest_springcam_images: {(time.time()-t0)*1000:.0f}ms, {len(images)} images")
    return images


def get_all_springcam_images(max_keys=None):
    """Get all springcam images from S3, newest first."""
    if not BOTO3_AVAILABLE:
        return []
    s3 = s3_client()
    paginator = s3.get_paginator('list_objects_v2')
    all_objects = []
    for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=SPRINGCAM_KEY_PREFIX):
        if "Contents" in page:
            all_objects.extend(page["Contents"])

    objects = sorted(
        [o for o in all_objects if o["Key"].endswith('.jpg')],
        key=lambda x: x["Key"], reverse=True
    )
    images = []
    for obj in objects:
        key = obj["Key"]
        timestamp = parse_timestamp_from_key(key) or obj["LastModified"].strftime("%Y-%m-%d %H:%M:%S")
        images.append({'key': key, 'timestamp': timestamp, 'last_modified': obj["LastModified"]})
        if max_keys and len(images) >= max_keys:
            break
    return images


SKYCAM_PREFIX = "skycam/"
SKYCAM_KEY_PREFIX = "skycam/sky_"


def skycam_thumb_key(key):
    """Convert a skycam image key to its thumbnail key.

    e.g. skycam/sky_20260406_093653.jpg
      -> skycam/thumb_800px_sky_20260406_093653.jpg
    """
    folder, _, basename = key.rpartition('/')
    return f"{folder}/thumb_800px_{basename}"


_skycam_images_cache = None
_skycam_images_cache_time = 0
_SKYCAM_CACHE_TTL = 600  # 10 minutes

def get_all_skycam_images(max_keys=None):
    """Get all skycam images from S3, newest first. Cached for 10 minutes."""
    import time
    global _skycam_images_cache, _skycam_images_cache_time
    if not BOTO3_AVAILABLE:
        return []

    now = time.time()
    if _skycam_images_cache is not None and (now - _skycam_images_cache_time) < _SKYCAM_CACHE_TTL:
        images = _skycam_images_cache
    else:
        s3 = s3_client()
        paginator = s3.get_paginator('list_objects_v2')
        all_objects = []
        # Search both old flat path and new date-based path
        for pfx in [SKYCAM_KEY_PREFIX, "skycam/20"]:
            for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=pfx):
                if "Contents" in page:
                    all_objects.extend(page["Contents"])

        objects = sorted(
            [o for o in all_objects if o["Key"].endswith('.jpg')],
            key=lambda x: x["LastModified"], reverse=True
        )
        images = []
        for obj in objects:
            key = obj["Key"]
            timestamp = parse_timestamp_from_key(key) or obj["LastModified"].strftime("%Y-%m-%d %H:%M:%S")
            images.append({'key': key, 'timestamp': timestamp, 'last_modified': obj["LastModified"]})

        _skycam_images_cache = images
        _skycam_images_cache_time = now

    if max_keys:
        return images[:max_keys]
    return images


SPRINGCAM_EARLIEST_DATE = "2026-03-04"  # First springcam image

SKYCAM_EARLIEST_DATE = "2026-04-06"  # First skycam image


def get_springcam_images_for_date(date_str):
    """Get springcam images for a specific date (YYYY-MM-DD), newest first."""
    if not BOTO3_AVAILABLE:
        return []
    prefix = f"springcam/spring_{date_str.replace('-', '')}"
    s3 = s3_client()
    try:
        images = []
        paginator = s3.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
            for obj in page.get('Contents', []):
                key = obj['Key']
                if not key.endswith('.jpg'):
                    continue
                timestamp = parse_timestamp_from_key(key) or obj['LastModified'].strftime('%Y-%m-%d %H:%M:%S')
                images.append({'key': key, 'timestamp': timestamp})
        images.sort(key=lambda x: x['timestamp'], reverse=True)
        return images
    except Exception as e:
        print(f"Error fetching springcam images for {date_str}: {e}")
        return []


# ── Starcam ──────────────────────────────────────────────────────────────────

STARCAM_PREFIX = "frames/"
STARCAM_KEY_PREFIX = "frames/star_"
STARCAM_EARLIEST_DATE = "2026-05-17"  # First starcam image


def starcam_thumb_key(key):
    """Convert a starcam image key to its 800px thumbnail key.

    e.g. frames/star_20260517_111057_stacked.jpg
      -> frames/thumb_800px_star_20260517_111057_stacked.jpg
    """
    folder, _, basename = key.rpartition('/')
    return f"{folder}/thumb_800px_{basename}"


def get_all_starcam_images(max_keys=None):
    """Get all starcam images from S3, newest first."""
    if not BOTO3_AVAILABLE:
        return []
    s3 = s3_client()
    paginator = s3.get_paginator('list_objects_v2')
    all_objects = []
    for page in paginator.paginate(Bucket=STARCAM_BUCKET, Prefix=STARCAM_KEY_PREFIX):
        if "Contents" in page:
            all_objects.extend(page["Contents"])

    objects = sorted(
        [o for o in all_objects if o["Key"].endswith('.jpg')],
        key=lambda x: x["Key"], reverse=True
    )
    images = []
    for obj in objects:
        key = obj["Key"]
        timestamp = parse_timestamp_from_key(key) or obj["LastModified"].strftime("%Y-%m-%d %H:%M:%S")
        images.append({'key': key, 'timestamp': timestamp, 'last_modified': obj["LastModified"]})
        if max_keys and len(images) >= max_keys:
            break
    return images


def get_starcam_images_for_date(date_str):
    """Get starcam images for a specific date (YYYY-MM-DD), newest first."""
    if not BOTO3_AVAILABLE:
        return []
    prefix = f"frames/star_{date_str.replace('-', '')}"
    s3 = s3_client()
    try:
        images = []
        paginator = s3.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=STARCAM_BUCKET, Prefix=prefix):
            for obj in page.get('Contents', []):
                key = obj['Key']
                if not key.endswith('.jpg'):
                    continue
                timestamp = parse_timestamp_from_key(key) or obj['LastModified'].strftime('%Y-%m-%d %H:%M:%S')
                images.append({'key': key, 'timestamp': timestamp})
        images.sort(key=lambda x: x['timestamp'], reverse=True)
        return images
    except Exception as e:
        print(f"Error fetching starcam images for {date_str}: {e}")
        return []


def get_skycam_day_list():
    """Generate list of days with skycam images, newest first. No S3 queries."""
    start = datetime.strptime(SKYCAM_EARLIEST_DATE, '%Y-%m-%d')
    end = datetime.utcnow()
    days = []
    current = end
    while current >= start:
        day_str = current.strftime('%Y-%m-%d')
        day_label = current.strftime('%Y-%m-%d (%A)')
        days.append({'date': day_str, 'label': day_label})
        current -= timedelta(days=1)
    return days


def get_skycam_images_for_date(date_str):
    """Get skycam images for a specific date (YYYY-MM-DD), newest first."""
    if not BOTO3_AVAILABLE:
        return []
    date_compact = date_str.replace('-', '')
    # Search both old flat path and new date-based path
    prefixes = [
        f"skycam/{date_str.replace('-', '/')}/sky_",     # new: skycam/2026/04/19/sky_
        f"skycam/sky_{date_compact}",                     # old: skycam/sky_20260419
    ]
    s3 = s3_client()
    try:
        images = []
        paginator = s3.get_paginator('list_objects_v2')
        for prefix in prefixes:
            for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
                for obj in page.get('Contents', []):
                    key = obj['Key']
                    if not key.endswith('.jpg'):
                        continue
                    timestamp = parse_timestamp_from_key(key) or obj['LastModified'].strftime('%Y-%m-%d %H:%M:%S')
                    images.append({'key': key, 'timestamp': timestamp})
        images.sort(key=lambda x: x['timestamp'], reverse=True)
        return images
    except Exception as e:
        print(f"Error fetching skycam images for {date_str}: {e}")
        return []


# Every camera's keys carry the compact date in the filename, and skycam's
# newer layout also carries it in the path:
#   frames/star_20260517_111057_stacked.jpg
#   springcam/spring_20260305_185436_stacked.jpg
#   skycam/sky_20260406_093515.jpg
#   skycam/2026/04/18/sky_20260418_120000.jpg   (path layout)
_DATE_IN_PATH = re.compile(r'/(\d{4})/(\d{2})/(\d{2})/')
_DATE_IN_NAME = re.compile(r'_(\d{4})(\d{2})(\d{2})_')


def _date_from_key(key):
    """The date a key belongs to, as the per-date views define it.

    The path layout wins when present. get_skycam_images_for_date() selects
    by folder prefix, so a frame written into skycam/2026/04/19/ with a
    post-midnight filename (sky_20260420_...) belongs to the 19th as far as
    the gallery is concerned; there is one such frame in April 2026.
    Counting it on the 20th would make the month view disagree by one with
    the day page it links to.
    """
    m = _DATE_IN_PATH.search(key) or _DATE_IN_NAME.search(key)
    return f'{m.group(1)}-{m.group(2)}-{m.group(3)}' if m else None


def _camera_period_prefixes(camera, period):
    """S3 bucket + key prefixes covering a whole period for one camera.

    period is 'YYYY', 'YYYY-MM' or 'YYYY-MM-DD'. These are exactly the
    prefixes the per-date lookups use, truncated, so the set of objects
    covered is identical, just gathered in one listing instead of per day.
    """
    parts = period.split('-')
    compact = ''.join(parts)
    if camera == 'starcam':
        return STARCAM_BUCKET, [f'frames/star_{compact}']
    if camera == 'springcam':
        return GARDENCAM_BUCKET, [f'springcam/spring_{compact}']
    if camera == 'skycam':
        # Two layouts coexist: skycam/YYYY/MM/DD/sky_… and skycam/sky_…
        return GARDENCAM_BUCKET, [
            'skycam/' + '/'.join(parts) + '/',
            f'skycam/sky_{compact}',
        ]
    raise ValueError(f'unknown camera: {camera}')


def find_latest_objects(camera, min_count, day_probe=7, months_back=24):
    """The most recent .jpg objects for a camera, as raw S3 entries.

    Two stages on purpose:

    1. A few small per-day listings. An active camera stops on the first or
       second, which is what the old per-camera code optimised for.
    2. Then a month at a time. The old code instead probed 60 *days* and,
       finding nothing, fell back to scanning the camera's whole prefix,
       so a dormant camera hit the worst case on every single request.
       springcam last captured 2026-05-17, so /springcam was paying 60 empty
       round trips plus a 5304-key scan to show three thumbnails.

    Deliberately no full-bucket fallback: months_back reaches further than
    any camera's history, so finding nothing means there is nothing, and a
    whole-prefix scan would only be a slow way to confirm it.
    """
    if not BOTO3_AVAILABLE:
        return []
    from datetime import date as _date
    s3 = s3_client()
    seen, objects = set(), []

    def _add(items):
        for obj in items:
            key = obj['Key']
            if key.endswith('.jpg') and key not in seen:
                seen.add(key)
                objects.append(obj)

    today = _date.fromisoformat(_today_london())

    for i in range(day_probe):
        day = today - timedelta(days=i)
        bucket, prefixes = _camera_period_prefixes(camera, day.isoformat())
        for prefix in prefixes:
            try:
                resp = s3.list_objects_v2(Bucket=bucket, Prefix=prefix,
                                          MaxKeys=200)
                _add(resp.get('Contents', []))
            except Exception:
                pass
        if len(objects) >= min_count:
            return objects

    month = today.replace(day=1)
    for _ in range(months_back):
        bucket, prefixes = _camera_period_prefixes(
            camera, month.strftime('%Y-%m'))
        try:
            paginator = s3.get_paginator('list_objects_v2')
            for prefix in prefixes:
                for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                    _add(page.get('Contents', []))
        except Exception:
            pass
        if len(objects) >= min_count:
            return objects
        month = (month - timedelta(days=1)).replace(day=1)

    return objects


def count_images_by_date(camera, period):
    """{date: n_images} for a whole period, in ONE listing per prefix.

    The gallery year/month/week views only ever needed counts, but they got
    them by calling get_<cam>_images_for_date() once per day: a client
    build and an S3 round trip each. A year view meant ~365 of those and
    reliably blew the 30s Lambda timeout (503). One prefix listing gives the
    same numbers.
    """
    if not BOTO3_AVAILABLE:
        return {}
    bucket, prefixes = _camera_period_prefixes(camera, period)
    counts = {}
    try:
        paginator = s3_client().get_paginator('list_objects_v2')
        for prefix in prefixes:
            for page in paginator.paginate(Bucket=bucket, Prefix=prefix):
                for obj in page.get('Contents', []):
                    key = obj['Key']
                    if not key.endswith('.jpg'):
                        continue
                    date = _date_from_key(key)
                    if date:
                        counts[date] = counts.get(date, 0) + 1
    except Exception as e:
        print(f'Error counting {camera} images for {period}: {e}')
        return {}
    return counts


def _iso_week_for_date(date_str):
    """Return ISO week string like '2026-W16' for a date string 'YYYY-MM-DD'."""
    dt = datetime.strptime(date_str, '%Y-%m-%d')
    iso_year, iso_week, _ = dt.isocalendar()
    return f"{iso_year}-W{iso_week:02d}"


def _today_london():
    """Return today's date as YYYY-MM-DD in Europe/London timezone."""
    try:
        from zoneinfo import ZoneInfo
        now = datetime.now(ZoneInfo('Europe/London'))
    except ImportError:
        now = datetime.utcnow()
    return now.strftime('%Y-%m-%d')


def _days_in_week(week_iso, earliest_date):
    """Return list of YYYY-MM-DD strings for days in given ISO week, bounded by earliest_date and today."""
    from datetime import date
    iso_year, iso_week = int(week_iso[:4]), int(week_iso.split('W')[1])
    monday = date.fromisocalendar(iso_year, iso_week, 1)
    earliest = date.fromisoformat(earliest_date)
    today = date.fromisoformat(_today_london())
    days = []
    for i in range(7):
        d = monday + timedelta(days=i)
        if d < earliest:
            continue
        if d > today:
            break
        days.append(d.isoformat())
    return days


def _days_in_month(month_str, earliest_date):
    """Return list of YYYY-MM-DD strings for days in given month, bounded by earliest_date and today."""
    from datetime import date
    import calendar
    year, month = int(month_str[:4]), int(month_str[5:7])
    earliest = date.fromisoformat(earliest_date)
    today = date.fromisoformat(_today_london())
    _, last_day = calendar.monthrange(year, month)
    days = []
    for d in range(1, last_day + 1):
        day = date(year, month, d)
        if day < earliest:
            continue
        if day > today:
            break
        days.append(day.isoformat())
    return days


def _weeks_in_month(month_str, earliest_date):
    """Return ordered list of ISO week strings that overlap with the given month."""
    days = _days_in_month(month_str, earliest_date)
    seen = []
    for d in days:
        w = _iso_week_for_date(d)
        if w not in seen:
            seen.append(w)
    return seen


def _months_in_year(year_str, earliest_date):
    """Return list of YYYY-MM strings for months in given year with possible content."""
    from datetime import date
    year = int(year_str)
    earliest = date.fromisoformat(earliest_date)
    today = date.fromisoformat(_today_london())
    months = []
    for m in range(1, 13):
        first = date(year, m, 1)
        if first > today:
            break
        import calendar
        _, last_day = calendar.monthrange(year, m)
        last = date(year, m, last_day)
        if last < earliest:
            continue
        months.append(f"{year}-{m:02d}")
    return months


def group_images_by_weeks(images):
    """Group images into weekly periods (Monday-Sunday)."""
    from collections import defaultdict
    from datetime import datetime

    weeks = defaultdict(list)

    for img in images:
        try:
            ts = img['timestamp']
            # Parse timestamp: YYYY-MM-DD HH:MM:SS
            dt = datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')

            # Get ISO week (returns (year, week_number, weekday))
            iso_year, iso_week, iso_weekday = dt.isocalendar()

            # Calculate Monday of this week
            # ISO weekday: 1=Monday, 7=Sunday
            days_since_monday = iso_weekday - 1
            monday = dt - timedelta(days=days_since_monday)

            # Week key format: "2026-W03 (Jan 13-19)"
            sunday = monday + timedelta(days=6)
            week_key = f"{iso_year}-W{iso_week:02d} ({monday.strftime('%b %d')}-{sunday.strftime('%b %d')})"

            weeks[week_key].append(img)
        except Exception as e:
            weeks['Unknown'].append(img)

    # Sort weeks in reverse chronological order
    sorted_weeks = sorted(weeks.items(), reverse=True)
    return sorted_weeks


def group_images_by_days(images):
    """Group images by individual days."""
    from collections import defaultdict
    from datetime import datetime

    days = defaultdict(list)

    for img in images:
        try:
            ts = img['timestamp']
            # Parse timestamp: YYYY-MM-DD HH:MM:SS
            dt = datetime.strptime(ts, '%Y-%m-%d %H:%M:%S')

            # Day key format: "2026-02-15 (Saturday)"
            day_key = dt.strftime('%Y-%m-%d (%A)')

            days[day_key].append(img)
        except:
            days['Unknown'].append(img)

    # Sort days in reverse chronological order
    sorted_days = sorted(days.items(), reverse=True)
    return sorted_days


def group_images_by_4hour_periods(images):
    """Group images into 4-hour time periods."""
    from collections import defaultdict

    periods = defaultdict(list)

    for img in images:
        # Parse the timestamp to get the hour
        try:
            ts = img['timestamp']
            # Format: YYYY-MM-DD HH:MM:SS
            date_part = ts.split()[0]
            hour = int(ts.split()[1].split(':')[0])

            # Calculate 4-hour period (0-3, 4-7, 8-11, 12-15, 16-19, 20-23)
            period_start = (hour // 4) * 4
            period_key = f"{date_part} {period_start:02d}:00-{(period_start+3):02d}:59"

            periods[period_key].append(img)
        except:
            periods['Unknown'].append(img)

    # Sort periods in reverse chronological order
    sorted_periods = sorted(periods.items(), reverse=True)
    return sorted_periods


def get_skycam_stats_for_date(day_str, thin_minutes=0):
    """Get skycam stats from DynamoDB for a given date (YYYY-MM-DD).
    If thin_minutes > 0, keep at most one point per thin_minutes interval.
    Returns list of dicts with 'timestamp', 'exposure_s', 'avg_brightness'.
    """
    if not BOTO3_AVAILABLE:
        return []
    try:
        from boto3.dynamodb.conditions import Key, Attr
        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('gardencam-stats')
        items = []
        query_kwargs = {
            'IndexName': 'date-index',
            'KeyConditionExpression': Key('date').eq(day_str),
            'FilterExpression': Attr('camera_name').eq('sky'),
        }
        while True:
            response = table.query(**query_kwargs)
            items.extend(response.get('Items', []))
            if 'LastEvaluatedKey' not in response:
                break
            query_kwargs['ExclusiveStartKey'] = response['LastEvaluatedKey']

        items.sort(key=lambda x: x.get('timestamp', ''))
        result = [
            {
                'timestamp': item.get('timestamp', ''),
                'exposure_s': float(item['exposure_s']) if 'exposure_s' in item else None,
                'avg_brightness': float(item.get('avg_brightness', 0)),
            }
            for item in items
        ]
        if thin_minutes > 0 and result:
            from datetime import datetime as _dt, timedelta
            gap = timedelta(minutes=thin_minutes)
            thinned = [result[0]]
            last = _dt.fromisoformat(result[0]['timestamp'])
            for r in result[1:]:
                try:
                    t = _dt.fromisoformat(r['timestamp'])
                except Exception:
                    continue
                if t - last >= gap:
                    thinned.append(r)
                    last = t
            result = thinned
        return result
    except Exception as e:
        print(f"Error fetching skycam stats for {day_str}: {e}")
        return []


def get_gardencam_stats(limit=500):
    """Get image statistics from DynamoDB."""
    if not BOTO3_AVAILABLE:
        return []

    try:
        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('gardencam-stats')

        response = table.scan(Limit=limit)
        items = response.get('Items', [])

        # Sort by timestamp
        items.sort(key=lambda x: x.get('timestamp', ''), reverse=True)

        return items
    except Exception as e:
        print(f"Error fetching stats from DynamoDB: {e}")
        return []


def get_image_stats_by_filename(filename):
    """Get statistics for a specific image from DynamoDB."""
    if not BOTO3_AVAILABLE:
        return None

    try:
        # Extract just the filename without path
        if '/' in filename:
            filename = filename.split('/')[-1]
        # Remove thumb_ prefix if present
        if filename.startswith('thumb_'):
            filename = filename[6:]

        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('gardencam-stats')

        response = table.get_item(Key={'filename': filename})
        return response.get('Item')
    except Exception as e:
        print(f"Error fetching stats for {filename}: {e}")
        return None


def should_display_image(stats):
    """Check if image should be displayed (filter out redundant bright daytime images)."""
    if not stats:
        return True  # Show images without stats

    brightness = float(stats.get('avg_brightness', 0))
    diff = float(stats.get('image_diff', 0))

    # Hide images with high brightness and low change (same criteria as capture script)
    # Only filter when diff was actually measured (> 0); diff == 0 means not calculated
    if brightness > 100 and 0 < diff < 15:
        return False

    return True


def calculate_time_delta(current_timestamp, previous_timestamp):
    """Calculate time delta between two timestamps and format as string.

    Returns string like "+2m", "+15m", "+1h 5m", etc.
    Returns empty string if calculation fails.
    """
    if not current_timestamp or not previous_timestamp:
        return ""

    try:
        # Parse timestamps - handle both "YYYY-MM-DD HH:MM:SS" and "HH:MM:SS" formats
        from datetime import datetime

        # If timestamps have dates, parse full format
        if ' ' in current_timestamp and len(current_timestamp) > 10:
            current_dt = datetime.strptime(current_timestamp, "%Y-%m-%d %H:%M:%S")
            previous_dt = datetime.strptime(previous_timestamp, "%Y-%m-%d %H:%M:%S")
        else:
            # Time-only format - assume same day
            current_dt = datetime.strptime(current_timestamp, "%H:%M:%S")
            previous_dt = datetime.strptime(previous_timestamp, "%H:%M:%S")

        # Calculate delta (previous is later/more recent, current is earlier in the list)
        # So we want previous - current to get the time gap
        delta_seconds = abs((previous_dt - current_dt).total_seconds())

        # Format delta
        minutes = int(delta_seconds / 60)
        hours = minutes // 60
        remaining_minutes = minutes % 60

        if hours > 0:
            if remaining_minutes > 0:
                return f"+{hours}h {remaining_minutes}m"
            else:
                return f"+{hours}h"
        elif minutes > 0:
            return f"+{minutes}m"
        else:
            return "+<1m"

    except Exception as e:
        print(f"Error calculating time delta: {e}")
        return ""


def format_stats_for_display(stats):
    """Format brightness, image diff, and SD for display with 3 significant figures."""
    if not stats:
        return ""

    brightness = float(stats.get('avg_brightness', 0))
    # Use image_diff (difference from previous image)
    diff = float(stats.get('image_diff', 0))
    # Use noise_floor as standard deviation
    sd = float(stats.get('noise_floor', 0))

    # Format to 3 significant figures
    from decimal import Decimal

    def format_sig_figs(value, sig_figs=3):
        if value == 0:
            return "0.00"
        d = Decimal(str(value))
        return f"{d:.{sig_figs}g}"

    brightness_str = format_sig_figs(brightness)
    diff_str = format_sig_figs(diff)
    sd_str = format_sig_figs(sd)

    return f" | B:{brightness_str} Δ:{diff_str} SD:{sd_str}"


def get_all_lambda_functions():
    """Get list of all Lambda functions with memory sizes."""
    if not BOTO3_AVAILABLE:
        return {}

    try:
        lambda_client = boto3.client('lambda', region_name=GARDENCAM_REGION)
        response = lambda_client.list_functions()
        functions = response.get('Functions', [])
        return {f['FunctionName']: {'memory_mb': f.get('MemorySize', 128)} for f in functions}
    except Exception as e:
        print(f"Error listing Lambda functions: {e}")
        return {}


def get_cloudwatch_metrics(function_name, days=30):
    """Get CloudWatch metrics for Lambda function."""
    if not BOTO3_AVAILABLE:
        return {}

    try:
        cloudwatch = boto3.client('cloudwatch', region_name=GARDENCAM_REGION)

        end_time = datetime.utcnow()
        start_time = end_time - timedelta(days=days)

        metrics = {}

        # Get invocations
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Invocations',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,  # 1 day
            Statistics=['Sum']
        )
        metrics['invocations'] = response.get('Datapoints', [])

        # Get errors
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Errors',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=['Sum']
        )
        metrics['errors'] = response.get('Datapoints', [])

        # Get throttles
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Throttles',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=['Sum']
        )
        metrics['throttles'] = response.get('Datapoints', [])

        # Get duration
        response = cloudwatch.get_metric_statistics(
            Namespace='AWS/Lambda',
            MetricName='Duration',
            Dimensions=[{'Name': 'FunctionName', 'Value': function_name}],
            StartTime=start_time,
            EndTime=end_time,
            Period=86400,
            Statistics=['Average', 'Maximum']
        )
        metrics['duration'] = response.get('Datapoints', [])

        return metrics
    except Exception as e:
        print(f"Error fetching CloudWatch metrics: {e}")
        return {}


def get_all_lambda_metrics(days=30):
    """Get CloudWatch metrics for all Lambda functions."""
    functions = get_all_lambda_functions()
    print(f"Found {len(functions)} Lambda functions: {list(functions.keys())}")
    all_metrics = {}

    for func_name, func_info in functions.items():
        metrics = get_cloudwatch_metrics(func_name, days)
        print(f"Metrics for {func_name}: {len(metrics)} metric types")
        if metrics:
            # Calculate totals
            total_invocations = sum(dp.get('Sum', 0) for dp in metrics.get('invocations', []))
            total_errors = sum(dp.get('Sum', 0) for dp in metrics.get('errors', []))
            total_throttles = sum(dp.get('Sum', 0) for dp in metrics.get('throttles', []))

            durations = [dp.get('Average', 0) for dp in metrics.get('duration', []) if dp.get('Average')]
            maxes = [dp.get('Maximum', 0) for dp in metrics.get('duration', []) if dp.get('Maximum')]

            avg_duration = sum(durations) / len(durations) if durations else 0
            max_duration = max(maxes) if maxes else 0
            error_rate = (total_errors / total_invocations * 100) if total_invocations > 0 else 0

            # GB-seconds: (memory_mb / 1024) * total_duration_seconds
            # avg_duration is ms, multiply by invocations to get total ms
            memory_gb = func_info['memory_mb'] / 1024
            total_duration_s = (avg_duration * total_invocations) / 1000
            gb_seconds = memory_gb * total_duration_s

            all_metrics[func_name] = {
                'invocations': total_invocations,
                'errors': total_errors,
                'throttles': total_throttles,
                'avg_duration': avg_duration,
                'max_duration': max_duration,
                'error_rate': error_rate,
                'memory_mb': func_info['memory_mb'],
                'gb_seconds': gb_seconds,
                'raw_metrics': metrics
            }

    return all_metrics


def categorize_path(path):
    """Categorize path into application."""
    if not path or path == '/':
        return 'root'

    path = path.lower()

    if 'gardencam' in path:
        return 'gardencam'
    elif 't3' in path or 'parklands' in path or 'surbiton' in path:
        return 't3-bus'
    elif 'lambda-stats' in path:
        return 'lambda-stats'
    elif 'memspeed' in path:
        return 'memspeed'
    elif 'groceries' in path:
        return 'groceries'
    elif 'contents' in path:
        return 'contents'
    elif 'gitinfo' in path:
        return 'gitinfo'
    elif 'event' in path:
        return 'debug'
    else:
        return 'other'


def get_ip_geolocation(ip_address):
    """Get geolocation data for an IP address using ip-api.com (free, no key needed)."""
    if not ip_address or ip_address == 'Unknown':
        return {'country': 'Unknown', 'city': 'Unknown', 'lat': 0, 'lon': 0}

    # Handle multiple IPs in X-Forwarded-For (take first one)
    if ',' in ip_address:
        ip_address = ip_address.split(',')[0].strip()

    try:
        import urllib.request
        import json

        url = f'http://ip-api.com/json/{ip_address}?fields=status,country,city,lat,lon'
        with urllib.request.urlopen(url, timeout=2) as response:
            data = json.loads(response.read().decode())

            if data.get('status') == 'success':
                return {
                    'country': data.get('country', 'Unknown'),
                    'city': data.get('city', 'Unknown'),
                    'lat': data.get('lat', 0),
                    'lon': data.get('lon', 0)
                }
    except Exception as e:
        print(f"Error getting geolocation for {ip_address}: {e}")

    return {'country': 'Unknown', 'city': 'Unknown', 'lat': 0, 'lon': 0}


def get_lambda_execution_stats(days=30):
    """Get Lambda execution statistics from DynamoDB for the last N days.

    Uses query (not scan) against known partition keys with a timestamp range,
    since the table has function_name (HASH) and timestamp (RANGE).
    """
    if not BOTO3_AVAILABLE:
        return []

    try:
        from boto3.dynamodb.conditions import Key

        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('lambda-execution-logs')

        cutoff = (datetime.utcnow() - timedelta(days=days)).isoformat() + 'Z'
        partition_keys = ['mywebsite-local', 'cvdev']

        items = []
        for pk in partition_keys:
            response = table.query(
                KeyConditionExpression=Key('function_name').eq(pk) & Key('timestamp').gte(cutoff)
            )
            items.extend(response.get('Items', []))

            while 'LastEvaluatedKey' in response:
                response = table.query(
                    KeyConditionExpression=Key('function_name').eq(pk) & Key('timestamp').gte(cutoff),
                    ExclusiveStartKey=response['LastEvaluatedKey']
                )
                items.extend(response.get('Items', []))

        items.sort(key=lambda x: x.get('timestamp', ''), reverse=True)
        return items
    except Exception as e:
        print(f"Error fetching Lambda execution stats from DynamoDB: {e}")
        return []


# ============================================================================
# Pi Fleet Status Dashboard
# ============================================================================

def get_pi_fleet_status():
    """Get Pi fleet status from DynamoDB."""
    if not BOTO3_AVAILABLE:
        return []

    try:
        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('pi-fleet-status')

        response = table.scan()
        items = response.get('Items', [])

        # Handle pagination
        while 'LastEvaluatedKey' in response:
            response = table.scan(ExclusiveStartKey=response['LastEvaluatedKey'])
            items.extend(response.get('Items', []))

        # Sort by hostname
        items.sort(key=lambda x: x.get('hostname', ''))

        return items
    except Exception as e:
        print(f"Error fetching pi-fleet status from DynamoDB: {e}")
        return []


def get_astro_storage_data():
    """Fetch (capacity, inventory) for /astro/storage from DynamoDB.

    capacity:  items from astro-host-capacity (one per host x filesystem).
    inventory: items from astro-storage-inventory (one per night x location).
    Both scanned whole: the tables are tiny (handful of hosts, tens of
    nights). Returns ([], []) on any error so the page still renders.
    """
    if not BOTO3_AVAILABLE:
        return [], []

    def _scan(name):
        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table(name)
        resp = table.scan()
        items = resp.get('Items', [])
        while 'LastEvaluatedKey' in resp:
            resp = table.scan(ExclusiveStartKey=resp['LastEvaluatedKey'])
            items.extend(resp.get('Items', []))
        return items

    try:
        capacity = _scan('astro-host-capacity')
    except Exception as e:
        print(f"Error fetching astro-host-capacity: {e}")
        capacity = []
    try:
        inventory = _scan('astro-storage-inventory')
    except Exception as e:
        print(f"Error fetching astro-storage-inventory: {e}")
        inventory = []
    return capacity, inventory


def format_uptime(seconds):
    """Format uptime in a human-readable way."""
    if not seconds:
        return "Unknown"

    days = seconds // 86400
    hours = (seconds % 86400) // 3600
    minutes = (seconds % 3600) // 60

    parts = []
    if days > 0:
        parts.append(f"{days}d")
    if hours > 0:
        parts.append(f"{hours}h")
    if minutes > 0 or not parts:
        parts.append(f"{minutes}m")

    return " ".join(parts)


def format_age(last_seen):
    """Return human-readable age string for a timestamp, e.g. '2 minutes ago'."""
    if not last_seen or last_seen == 'Never':
        return 'Never'
    try:
        from dateutil import parser as dtparser
        last_seen_dt = dtparser.parse(last_seen)
    except Exception:
        try:
            last_seen_dt = datetime.fromisoformat(last_seen.replace('Z', '+00:00'))
        except Exception:
            return last_seen
    now = datetime.now(timezone.utc)
    delta = int((now - last_seen_dt).total_seconds())
    if delta < 60:
        return f"{delta}s ago"
    elif delta < 3600:
        m = delta // 60
        return f"{m} minute{'s' if m != 1 else ''} ago"
    elif delta < 86400:
        h = delta // 3600
        return f"{h} hour{'s' if h != 1 else ''} ago"
    else:
        d = delta // 86400
        return f"{d} day{'s' if d != 1 else ''} ago"


def is_pi_online(last_seen):
    """Check if Pi is online based on last_seen timestamp."""
    if not last_seen:
        return False

    try:
        from dateutil import parser
        last_seen_dt = parser.parse(last_seen)
    except:
        try:
            last_seen_dt = datetime.fromisoformat(last_seen.replace('Z', '+00:00'))
        except:
            return False

    # Consider online if seen in last 2 minutes
    now = datetime.now(timezone.utc)
    delta = (now - last_seen_dt).total_seconds()
    return delta < 120


def render_pi_fleet_page(pis):
    """Render the Pi Fleet dashboard HTML: delegated to routes/pi_fleet.py."""
    from routes.pi_fleet import render_pi_fleet_page as _render
    return _render(
        pis,
        is_pi_online=is_pi_online,
        format_uptime=format_uptime,
        format_age=format_age,
        format_to_sigfigs=format_to_sigfigs,
        theme_css_js=THEME_CSS_JS,
    )


# ============================================================================
# t3 - Terse Transport Times (Parklands stop, K2 bus)
# ============================================================================

TFL_API_BASE = "https://api.tfl.gov.uk"
T3_BUSES_PER_DIRECTION = 2

# Stop configurations for K2 bus
T3_STOPS = {
    'parklands': {
        'name': 'Parklands',
        'inbound': '490010781S',   # Parklands southbound (towards Kingston)
        'outbound': '490010781N',  # Parklands northbound (towards Hook)
        'inbound_dest': 'Kingston',
        'outbound_dest': 'Hook'
    },
    'surbiton': {
        'name': 'Surbiton Station',
        'outbound': '490015165B',  # Surbiton Station towards Hook
        'outbound_dest': 'Hook'
        # No inbound - only show outbound at Surbiton
    }
}

# Legacy constants for backwards compatibility
T3_STOP_INBOUND = T3_STOPS['parklands']['inbound']
T3_STOP_OUTBOUND = T3_STOPS['parklands']['outbound']

# In-Lambda cache: {stop_id: (timestamp, data)}: avoids hitting TfL more than once per TTL
_t3_cache = {}
T3_CACHE_TTL = 30  # seconds


def t3_fetch_stop(stop_id, api_key=None):
    """Fetch arrivals for a specific stop. Returns seconds. Caches for T3_CACHE_TTL seconds."""
    import time
    now = time.time()
    if stop_id in _t3_cache:
        ts, cached = _t3_cache[stop_id]
        if now - ts < T3_CACHE_TTL:
            return cached, None

    url = f"{TFL_API_BASE}/StopPoint/{stop_id}/Arrivals"
    if api_key:
        url += f"?app_key={api_key}"

    try:
        req = urllib.request.Request(url)
        req.add_header('User-Agent', 't3-terse-transport-times/1.0')
        with urllib.request.urlopen(req, timeout=10) as response:
            data = json.loads(response.read().decode())
        result = [a.get('timeToStation', 0) for a in data]
        _t3_cache[stop_id] = (now, result)
        return result, None
    except urllib.error.HTTPError as e:
        try:
            body = e.read().decode()
        except Exception:
            body = ''
        return [], f"HTTP {e.code}: {body or e.reason}"
    except Exception as e:
        return [], str(e)


def t3_seconds_to_quarter_minutes(seconds):
    """Convert seconds to quarter-minute string (e.g., 5, 5¼, 5½, 5¾)."""
    minutes = seconds // 60
    remainder = seconds % 60
    if remainder < 15:
        return str(minutes)
    elif remainder < 30:
        return f"{minutes}¼"
    elif remainder < 45:
        return f"{minutes}½"
    else:
        return f"{minutes}¾"


def t3_fetch_arrivals(api_key=None, stop='parklands'):
    """Fetch bus arrivals for specified stop from TfL API."""
    stop_config = T3_STOPS.get(stop, T3_STOPS['parklands'])

    result = {}
    errors = []

    # Fetch inbound if available for this stop
    if 'inbound' in stop_config:
        inbound, err = t3_fetch_stop(stop_config['inbound'], api_key)
        if err:
            errors.append(err)
        else:
            inbound.sort()
            result['inbound'] = inbound[:T3_BUSES_PER_DIRECTION]

    # Fetch outbound if available for this stop
    if 'outbound' in stop_config:
        outbound, err = t3_fetch_stop(stop_config['outbound'], api_key)
        if err:
            errors.append(err)
        else:
            outbound.sort()
            result['outbound'] = outbound[:T3_BUSES_PER_DIRECTION]

    if not result and errors:
        return {}, '; '.join(errors)

    return result, None


def t3_format_html(arrivals):
    from routes.t3 import t3_format_html as _f
    return _f(arrivals, theme_css_js=THEME_CSS_JS,
              t3_seconds_to_quarter_minutes=t3_seconds_to_quarter_minutes)


def t3_format_json(arrivals, stop='parklands'):
    """Format arrivals as JSON for API consumers."""
    stop_config = T3_STOPS.get(stop, T3_STOPS['parklands'])

    result = {
        "stop": stop_config['name'],
        "route": "K2",
        "timestamp": datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ'),
    }

    # Add inbound if available for this stop
    if 'inbound' in stop_config:
        result["inbound"] = {
            "destination": stop_config['inbound_dest'],
            "seconds": arrivals.get('inbound', [])
        }

    # Add outbound if available for this stop
    if 'outbound' in stop_config:
        result["outbound"] = {
            "destination": stop_config['outbound_dest'],
            "seconds": arrivals.get('outbound', [])
        }

    return json.dumps(result)


# ============================================================================
# Memspeed - Memory bandwidth benchmark visualization
# ============================================================================

def get_memspeed_results():
    """Get all memspeed benchmark results from S3."""
    if not BOTO3_AVAILABLE:
        return []

    s3 = s3_client()
    results = []

    try:
        paginator = s3.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=MEMSPEED_RESULTS_PREFIX):
            if "Contents" not in page:
                continue
            for obj in page["Contents"]:
                key = obj["Key"]
                if not key.endswith('.json'):
                    continue
                try:
                    response = s3.get_object(Bucket=GARDENCAM_BUCKET, Key=key)
                    data = json.loads(response['Body'].read().decode('utf-8'))
                    data['_key'] = key
                    results.append(data)
                except Exception as e:
                    print(f"Error reading {key}: {e}")
    except Exception as e:
        print(f"Error listing memspeed results: {e}")

    return results


def get_memspeed_downloads():
    """Get list of available memspeed downloads from S3."""
    if not BOTO3_AVAILABLE:
        return []

    s3 = s3_client()
    downloads = []

    try:
        paginator = s3.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=MEMSPEED_DOWNLOADS_PREFIX):
            if "Contents" not in page:
                continue
            for obj in page["Contents"]:
                key = obj["Key"]
                filename = key.replace(MEMSPEED_DOWNLOADS_PREFIX, '')
                if not filename:
                    continue
                downloads.append({
                    'key': key,
                    'filename': filename,
                    'size': obj['Size'],
                    'last_modified': obj['LastModified'].isoformat()
                })
    except Exception as e:
        print(f"Error listing memspeed downloads: {e}")

    return downloads


def get_memspeed_download_url(key, expires_in=3600):
    """Generate presigned URL for a memspeed download."""
    if not BOTO3_AVAILABLE:
        return None
    s3 = s3_client()
    return s3.generate_presigned_url(
        'get_object',
        Params={'Bucket': GARDENCAM_BUCKET, 'Key': key},
        ExpiresIn=stable_expires(expires_in)
    )


def save_memspeed_result(data):
    """Save a memspeed benchmark result to S3."""
    if not BOTO3_AVAILABLE:
        return False, "S3 not available"

    # Validate required fields
    required = ['machine', 'data']
    for field in required:
        if field not in data:
            return False, f"Missing required field: {field}"

    # Add timestamp if not present
    if 'timestamp' not in data:
        data['timestamp'] = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')

    # Generate key from machine name and timestamp
    machine = data['machine'].replace(' ', '_').replace('/', '_')
    ts = data['timestamp'].replace(':', '-').replace('T', '_').split('.')[0]
    key = f"{MEMSPEED_RESULTS_PREFIX}{machine}_{ts}.json"

    try:
        s3 = s3_client()
        s3.put_object(
            Bucket=GARDENCAM_BUCKET,
            Key=key,
            Body=json.dumps(data, indent=2),
            ContentType='application/json'
        )
        return True, key
    except Exception as e:
        return False, str(e)


def render_memspeed_page(results, downloads):
    from routes.memspeed import render_memspeed_page as _f
    return _f(results, downloads, theme_css_js=THEME_CSS_JS)

MYWEBSITE_CONTENTS_TABLE = "mywebsite-contents"


def get_srfcplus_cookie():
    """Fetch the stored SRFC session cookie from SSM (not cached: user can update it)."""
    return get_parameter(SRFCPLUS_COOKIE_PARAM)


def save_srfcplus_cookie(value):
    """Save the SRFC session cookie to SSM Parameter Store."""
    if not BOTO3_AVAILABLE:
        return False
    try:
        ssm = ssm_client()
        ssm.put_parameter(Name=SRFCPLUS_COOKIE_PARAM, Value=value, Type='SecureString', Overwrite=True)
        return True
    except Exception as e:
        print(f"Error saving SRFC cookie: {e}")
        return False


def fetch_srfcplus_homepage(cookie):
    """Fetch and sanitise the real SRFC homepage. Returns (html, error)."""
    import urllib.request, re

    try:
        req = urllib.request.Request(
            'https://www.mysurbitonracketfitness.com/pages/homepage.aspx',
            headers={
                'Cookie': cookie,
                'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
                'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
                'Accept-Language': 'en-GB,en;q=0.9',
            }
        )
        with urllib.request.urlopen(req, timeout=20) as resp:
            final_url = resp.url
            html = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        return None, str(e)

    if 'login.aspx' in final_url.lower():
        return None, 'expired'

    # Fix relative URLs: add <base> tag so images/CSS/JS load from the real site
    html = html.replace('<head>', '<head>\n  <base href="https://www.mysurbitonracketfitness.com/pages/">', 1)

    # Remove financial / personal alert tiles: keep only the booking count tile
    # Each tile: <div class="alerttile ...">...<div class="alerttextpanel ...">text</div></a></div>
    STRIP_KEYWORDS = ['invoice', 'virtual wallet', '£', 'profile image',
                      'bar will be closed', 'private function', 'closed from']

    def filter_tile(m):
        tile = m.group(0)
        if any(kw in tile.lower() for kw in STRIP_KEYWORDS):
            return ''
        return tile

    html = re.sub(r'<div class="alerttile[^"]*">.*?</a>\s*</div>', filter_tile, html, flags=re.DOTALL)
    # Also strip plain message tiles (bar notices, announcements: no <a> wrapper)
    html = re.sub(r'<div class="alerttile[^"]*">(?:(?!alerttile).)*alerttilemessage.*?</div>\s*</div>',
                  '', html, flags=re.DOTALL)

    # Inject SRFC Plus top bar
    top_bar = (
        '<div style="background:#1a3070;color:#fff;text-align:center;padding:5px 0;'
        'font-size:11px;font-family:Quicksand,\'Open Sans\',sans-serif;letter-spacing:1px;">'
        'SRFC PLUS &nbsp;|&nbsp; '
        '<a href="/srfcplus/update-cookie" style="color:#87b4e8;">update session</a>'
        ' &nbsp;|&nbsp; '
        '<a href="/contents" style="color:#87b4e8;">petergrecian.co.uk</a>'
        '</div>'
    )
    html = re.sub(r'(<body[^>]*>)', r'\1' + top_bar, html, count=1)

    return html, None


def render_srfcplus_setup_page(message=None, success=False):
    from routes.srfcplus_setup import render_srfcplus_setup_page as _f
    return _f(message=message, success=success)

def fetch_srfcplus_bookings(cookie, sport=None):
    """Fetch bookings from ManageOurClub contact statement page.
    Uses /pages/contact/contactstatement.aspx which loads directly with auth
    and contains a DevExpress grid with booking descriptions including court and time."""
    import urllib.request, re
    from datetime import datetime

    if not cookie:
        return {'error': 'No cookie provided'}

    try:
        url = 'https://www.mysurbitonracketfitness.com/pages/contact/contactstatement.aspx'
        req = urllib.request.Request(url, headers={
            'Cookie': cookie,
            'User-Agent': 'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Accept-Language': 'en-GB,en;q=0.9',
        })
        with urllib.request.urlopen(req, timeout=20) as resp:
            final_url = resp.url
            body = resp.read().decode('utf-8', errors='replace')
    except Exception as e:
        return {'error': str(e)}

    if 'login.aspx' in final_url.lower():
        return {'error': 'Session expired: please refresh your cookie from the portal'}

    # Extract DevExpress grid rows
    rows = re.findall(r'<tr[^>]*class="[^"]*dxgvDataRow[^"]*"[^>]*>(.*?)</tr>', body, re.DOTALL)
    if not rows:
        return {'bookings': [], 'note': 'No data found: page structure may have changed'}

    today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
    bookings = []

    for row in rows:
        cells = re.findall(r'<td[^>]*>(.*?)</td>', row, re.DOTALL)
        cells = [re.sub(r'<[^>]+>', '', c).strip().replace('&nbsp;', '').strip() for c in cells]
        if len(cells) < 3:
            continue

        row_type = cells[0]
        date_str = cells[1]
        description = cells[2]

        if row_type != 'Booking':
            continue

        # Only future bookings
        try:
            row_date = datetime.strptime(date_str, '%d %b %Y')
            if row_date < today:
                continue
        except ValueError:
            pass

        if sport and sport.lower() not in description.lower():
            continue

        booking = {'date': date_str, 'description': description}

        # "Booking for X on Day D Mon YYYY - Venue - Padel Court N from HH:MM to HH:MM"
        m = re.search(r'on (\w{3} \d+ \w+ \d{4}) - [^-]+ - (Padel[^-]+?) from (\d{2}:\d{2}) to (\d{2}:\d{2})', description)
        if m:
            booking['event_date'] = m.group(1)
            booking['court'] = m.group(2).strip()
            booking['start'] = m.group(3)
            booking['end'] = m.group(4)
        else:
            # "Place booked for X on DayName Event Name on Day Mon at Venue"
            m2 = re.search(r'on (\w{3} \d+ \w+)(?: \d{4})? at ', description)
            if m2:
                booking['event_date'] = m2.group(1)
            # Extract event name
            m3 = re.search(r'(?:Booking|Place booked) for [^-]+ - (.+)', description)
            if not m3:
                m3 = re.search(r'Invoice \d+ - (.+)', description)
            booking['label'] = m3.group(1).strip() if m3 else description

        bookings.append(booking)

    return {'bookings': bookings, 'count': len(bookings), 'sport': sport}


def render_srfcplus_page():
    from routes.srfcplus import render_srfcplus_page as _f
    return _f()

def render_contents_page(private=False):
    from routes.contents import render_contents_page as _f
    return _f(theme_css_js=THEME_CSS_JS, private=private)

def render_gotg_page():
    """Render GOTG page: delegated to routes/gotg.py."""
    from routes.gotg import render_gotg_page as _render
    return _render(theme_css_js=THEME_CSS_JS)


def render_stereo_page(img_param=None, video_param=None, svideo_param=None,
                       place_param=None, videos_param=None, beauty_param=None):
    from routes.stereo import (render_index_page, render_place_page, render_videos_page,
                               render_viewer_page, render_video_viewer_page,
                               render_video_sphere_page, render_beauty_page)
    if svideo_param:
        return render_video_sphere_page(theme_css_js=THEME_CSS_JS, video_file=svideo_param)
    if video_param:
        return render_video_viewer_page(theme_css_js=THEME_CSS_JS, video_file=video_param)
    if img_param:
        return render_viewer_page(theme_css_js=THEME_CSS_JS, img_param=img_param)
    if place_param:
        return render_place_page(theme_css_js=THEME_CSS_JS, place=place_param)
    if videos_param in ("visible", "invisible"):
        return render_videos_page(theme_css_js=THEME_CSS_JS, visibility=videos_param)
    if beauty_param:
        return render_beauty_page(theme_css_js=THEME_CSS_JS)
    return render_index_page(theme_css_js=THEME_CSS_JS)


def render_manim_page():
    """Render Manim animations page: delegated to routes/manim.py."""
    from routes.manim import render_manim_page as _render
    return _render(theme_css_js=THEME_CSS_JS)


def render_site_test_page():
    """Render the site test page: delegated to template."""
    _dir = os.path.join(os.path.dirname(__file__), "templates")
    with open(os.path.join(_dir, "site_test.html")) as f:
        return f.read().format(theme_css_js=THEME_CSS_JS)


def render_privacy_page():
    """Render the privacy policy: delegated to template.

    Cited as the privacy policy of the `rclone-gdrive` Google OAuth client on
    its published consent screen, so this route must keep resolving to a real
    page rather than falling through to the contents catch-all.
    """
    _dir = os.path.join(os.path.dirname(__file__), "templates")
    with open(os.path.join(_dir, "privacy.html")) as f:
        return f.read().format(theme_css_js=THEME_CSS_JS)


def render_biog_page():
    """Biography: delegated to template. Prose is Peter's; nothing here is
    generated, which is why the template ships with a placeholder section
    rather than filler."""
    _dir = os.path.join(os.path.dirname(__file__), "templates")
    with open(os.path.join(_dir, "biog.html")) as f:
        return f.read().format(theme_css_js=THEME_CSS_JS)


def render_ai_memory_page():
    """An introduction to strand methodology: delegated to template.

    The subject belongs to the aifabric strand, not to this site's keeper;
    this page is a public rendering of it, and the wording was routed there
    for review rather than treated as ordinary site copy.
    """
    _dir = os.path.join(os.path.dirname(__file__), "templates")
    path = os.path.join(_dir, "ai-memory.html")
    with open(path) as f:
        return f.read().format(theme_css_js=THEME_CSS_JS,
                               updated=_ai_memory_updated(path))


def _ai_memory_updated(path):
    """The byline date: stamped by ./deploy from the template's git history,
    so it moves with every edit. Without a deploy (tests, local runs) the
    file's mtime stands in."""
    try:
        from build_info import AI_MEMORY_UPDATED
        d = datetime.strptime(AI_MEMORY_UPDATED, "%Y-%m-%d")
    except (ImportError, ValueError):
        d = datetime.fromtimestamp(os.path.getmtime(path))
    return f"{d.day} {d.strftime('%B %Y')}"


def render_404_page(path):
    """The page for a path no branch claimed.

    Until now the dispatch chain's `else` rendered the contents page with a
    200, so every typo, probe and missing asset looked like a real page:
    a billed invocation, nothing cacheable, and duplicate URLs for indexers.
    A genuine 404 with a short Cache-Control lets Cloudflare absorb the
    repeat traffic and lets crawlers drop the URL.
    """
    safe = (path or '/').replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')
    if len(safe) > 120:
        safe = safe[:120] + '&hellip;'
    return f"""<!DOCTYPE html>
<html lang="en">
  <head>
    <title>404: Not Found</title>
    <meta name="viewport" content="width=device-width, initial-scale=1">
    <meta name="robots" content="noindex">
    <style>
      body {{ background:#000; color:#E0E0E0; margin:0;
             font-family:-apple-system,'SF Pro Display','Inter','Roboto',sans-serif; }}
      .card {{ max-width:32rem; margin:4rem auto; padding:2rem;
              background:#161616; border-radius:12px; }}
      h1 {{ font-size:3rem; margin:0 0 .5rem; color:#FF3B30; }}
      p {{ color:#8E8E93; line-height:1.5; }}
      code {{ color:#E0E0E0; word-break:break-all; }}
      a {{ color:#007AFF; text-decoration:none; }}
    </style>
  </head>
  <body>
    <div class="card">
      <h1>404</h1>
      <p>No page at <code>{safe}</code>.</p>
      <p><a href="/contents">Contents</a></p>
    </div>
  </body>
</html>"""


def _access_log(event, context, response, duration_ms, error=None):
    """Emit exactly one structured JSON line per request.

    One line, one request, every field joinable without a second record;
    the old free-text prints put path and source IP in separate CloudWatch
    records, joinable only on @requestId. Those prints are kept because
    tools/backfill_*.py still parse them; this is the format to query.
    """
    try:
        headers = event.get('headers', {}) or {}

        def h(*names, default=''):
            for n in names:
                v = headers.get(n)
                if v is not None:
                    return v
            return default

        rc = event.get('requestContext', {}) or {}
        method = (rc.get('http', {}) or {}).get('method') or rc.get('httpMethod') or event.get('httpMethod', '')
        path = event.get('rawPath') or event.get('path', '')
        qs = event.get('rawQueryString') or urllib.parse.urlencode(event.get('queryStringParameters') or {})

        # X-Forwarded-For is a chain; the client is the first entry.
        ip = h('X-Forwarded-For', 'x-forwarded-for').split(',')[0].strip()

        body = (response or {}).get('body') or ''
        record = {
            'evt': 'access',
            'ts': datetime.now(timezone.utc).isoformat(),
            'req': getattr(context, 'aws_request_id', ''),
            'method': method,
            'path': path,
            'qs': qs,
            'status': (response or {}).get('statusCode', 500),
            'ms': round(duration_ms, 1),
            'bytes': len(body),
            'ip': ip,
            'ua': h('User-Agent', 'user-agent')[:400],
            'ref': h('Referer', 'referer')[:400],
            'host': h('Host', 'host'),
            'stage': rc.get('stage', ''),
            'country': h('CF-IPCountry', 'cf-ipcountry'),
            'ray': h('CF-Ray', 'cf-ray'),
        }
        if error is not None:
            record['error'] = f'{type(error).__name__}: {error}'[:400]
        print(json.dumps(record, separators=(',', ':'), default=str))
    except Exception as e:                      # logging must never break a page
        print(f'access log failed: {e}')


# ---------------------------------------------------------------------------
# Route handlers, extracted from the old _dispatch if/elif chain.
#
# Each takes the request bundle `rq` and returns EITHER a complete response
# dict (returned to API Gateway unchanged) OR an HTML string, which the
# epilogue in _dispatch wraps with the favicon and the standard headers.
# Both conventions existed in the original chain -- 41 branches returned a
# dict, 41 accumulated into `html` and fell through -- and both are kept.
# ---------------------------------------------------------------------------


class _Request:
    """Everything _dispatch's prelude computed, handed to one handler.

    __slots__ because this is built on every invocation; the handlers unpack
    it into locals so the extracted bodies read exactly as they did when they
    were branches of one long function.
    """

    __slots__ = ('event', 'context', 'path', 'route', 'stage', 'host',
                 'root', 'ip', 'headers', 'fav', 'start_time')

    def __init__(self, **kw):
        for k, v in kw.items():
            setattr(self, k, v)


_PREFIX = 'prefix'   # sentinels for the pattern table, compared with `is`
_PRED = 'pred'


def _route_favicon_ico(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'image/x-icon',
            'Cache-Control': 'public, max-age=86400',
        },
        'isBase64Encoded': True,
        'body': FAVICON_ICO_B64 or FAVICON_PNG_B64,
    }


def _route_favicon_png(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'image/png',
            'Cache-Control': 'public, max-age=86400',
        },
        'isBase64Encoded': True,
        'body': FAVICON_PNG_B64,
    }


def _route_favicon_svg(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 200,
        'headers': {
            'Content-Type': 'image/svg+xml',
            'Cache-Control': 'public, max-age=86400',
        },
        'body': FAVICON_SVG,
    }


def _route_robots_txt(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 200,
        'headers': {'Content-Type': 'text/plain'},
        'body': (
            'User-agent: *\n'
            'Allow: /\n'
            'Allow: /cv\n'
            'Allow: /contents\n'
            'Allow: /privacy\n'
            'Disallow: /event\n'
            'Disallow: /gitinfo\n'
            'Disallow: /lambda-stats\n'
            'Disallow: /gardencam\n'
            'Disallow: /memspeed\n'
            'Disallow: /groceries\n'
            'Disallow: /pi-fleet\n'
            'Disallow: /t3\n'
            'Disallow: /rcr\n'
            'Disallow: /us-vs-the-machines\n'
            # 2026-12-01: crawlers on these pages pulled ~20 GB/day of S3
            # egress through the presigned image/video links they carry.
            'Disallow: /astro/*/night\n'
            'Disallow: /skycam\n'
            'Disallow: /springcam\n'
            'Disallow: /stereo\n'
            '\n'
            'User-agent: PoliasBot\n'
            'Disallow: /\n'
        )
    }


def _route_event(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html += '<div style="text-align: center; margin: 1rem;"><a href="contents" style="color: #4a9eff; text-decoration: none;">Home</a></div>'
    html += 'log_group = ' + context.log_group_name + '<br>'
    html += 'log_stream = ' + context.log_stream_name + '<br>' 
    html += 'path = ' + path + '<br>'
    html += 'stage = ' + stage + '<br>'
    html += 'root = ' + root + '<br>'
    html += 'pwd = ' + os.getcwd() + '<br>'
    for ff in os.listdir(os.getcwd()):
        html += ff + ', '
    html += '<br>'
    for key in event.keys():
        html += "_______________________" + key + "_________________________<br>"
        html += pformat(event[key]).replace(',', ',<br>') + "<br><br>"
    return html


def _route_gitinfo(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html = open("gitinfo.html", "r").read()
    return html


def _route_cv(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html += open('cv.html', 'r').read()
    return html


def _route_contents(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html += render_contents_page()
    return html


def _route_my_contents(rq):
    """Private navigation: the same table as /contents, plus the entries
    marked auth_required.

    Guarded by GARDENCAM_PASSWORD, the de-facto house password that already
    stands in front of every page this one links to, so it introduces no new
    credential. Not linked from the public page: you bookmark it.

    no-store matters here. /contents is edge-cached for 1h
    (cloudflare/cache.tf), and while that rule is `path eq "/contents"` and so
    does not match this path, an authenticated page should say so itself
    rather than rely on a neighbouring rule staying exact.
    """
    event = rq.event
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {'Content-Type': 'text/html',
                        'Cache-Control': 'no-store',
                        'WWW-Authenticate': 'Basic realm="Private contents"'}
        }
    return {
        'statusCode': 200,
        'body': render_contents_page(private=True),
        'headers': {'Content-Type': 'text/html; charset=utf-8',
                    'Cache-Control': 'no-store'}
    }


def _route_groceries(rq):
    """Household grocery shop, from the groceries strand's published summary.

    Same guard and no-store as /my-contents: it lists what the house buys.
    """
    if not check_basic_auth(rq.event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {'Content-Type': 'text/html',
                        'Cache-Control': 'no-store',
                        'WWW-Authenticate': 'Basic realm="groceries"'}
        }
    data = None
    if BOTO3_AVAILABLE:
        try:
            obj = s3_client().get_object(Bucket=GARDENCAM_BUCKET, Key='groceries/latest.json')
            data = json.loads(obj['Body'].read().decode('utf-8'))
        except Exception as e:
            print(f"groceries: could not read summary: {e}")
    from routes.groceries import render_groceries_page
    return {
        'statusCode': 200,
        'body': render_groceries_page(data, theme_css_js=THEME_CSS_JS),
        'headers': {'Content-Type': 'text/html; charset=utf-8',
                    'Cache-Control': 'no-store'}
    }


def _route_site_test(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html = render_site_test_page()
    return html


def _route_biog(rq):
    return render_biog_page()


def _route_ai_memory(rq):
    return render_ai_memory_page()


def _route_privacy(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html = render_privacy_page()
    return html


def _route_calendaralarm(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, CALENDARALARM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="calendaralarm"'
            }
        }
    from routes import calendaralarm as _ca
    # Strip the optional /{stage} prefix, then the /calendaralarm root.
    rel = path
    if rel.startswith(f'/{stage}/calendaralarm'):
        rel = rel[len(f'/{stage}'):]
    subpath = rel[len('/calendaralarm'):]  # '' | '/api/rules' | '/api/rules/<id>'
    method = event.get('requestContext', {}).get('http', {}).get('method') \
        or event.get('httpMethod', 'GET')
    if subpath.startswith('/api'):
        body = event.get('body', '') or ''
        if event.get('isBase64Encoded', False):
            body = base64.b64decode(body).decode('utf-8')
        return _ca.handle_api(method, subpath[len('/api'):], body)
    # Page (GET); anything non-GET on the page path is not meaningful.
    return _ca.render_page()


def _route_glacier(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GLACIER_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="Glacier Archive"'
            }
        }
    subpath = path.split('/glacier', 1)[1]
    s3_glacier = s3_client(GLACIER_REGION)
    if subpath.startswith('/thumbs/'):
        rel = subpath[len('/thumbs/'):]
        # users/peter/thumbs/<archive>/<nn>.jpg: refuse traversal
        if '..' in rel or not rel.endswith('.jpg'):
            return {'statusCode': 404, 'body': 'not found',
                    'headers': {'Content-Type': 'text/plain'}}
        url = s3_glacier.generate_presigned_url(
            'get_object',
            Params={'Bucket': GLACIER_BUCKET,
                    'Key': f'{GLACIER_PREFIX}thumbs/{rel}'},
            ExpiresIn=300)
        return {'statusCode': 302,
                'headers': {'Location': url,
                            'Cache-Control': 'private, max-age=290'}}
    try:
        page = s3_glacier.get_object(
            Bucket=GLACIER_BUCKET,
            Key=f'{GLACIER_PREFIX}site/index.html')['Body'].read()
        return {'statusCode': 200, 'body': page.decode('utf-8'),
                'headers': {'Content-Type': 'text/html',
                            'Cache-Control': 'private, max-age=300'}}
    except Exception as e:
        print(f"glacier page fetch failed: {e}")
        return {'statusCode': 503,
                'body': '<html><body><h1>Glacier page not generated yet'
                        '</h1><p>Run glacier-app site/render.py.</p>'
                        '</body></html>',
                'headers': {'Content-Type': 'text/html'}}


def _route_gardencam_capture(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': json.dumps({'error': 'Unauthorized'}),
            'headers': {
                'Content-Type': 'application/json',
                'WWW-Authenticate': 'Basic realm="Garden Camera"'
            }
        }

    # Write command to DynamoDB
    try:
        dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
        table = dynamodb.Table('gardencam-commands')

        command_id = f"capture_{datetime.utcnow().strftime('%Y%m%d_%H%M%S')}"
        item = {
            'command_id': command_id,
            'command': 'take_picture',
            'status': 'pending',
            'created_at': datetime.utcnow().isoformat(),
            'requested_by': event['headers'].get('X-Forwarded-For', 'unknown')
        }

        table.put_item(Item=item)

        return {
            'statusCode': 200,
            'body': json.dumps({'message': 'Capture command sent! Image will appear shortly.', 'command_id': command_id}),
            'headers': {'Content-Type': 'application/json'}
        }
    except Exception as e:
        print(f"Error writing capture command: {e}")
        return {
            'statusCode': 500,
            'body': json.dumps({'error': 'Failed to send capture command'}),
            'headers': {'Content-Type': 'application/json'}
        }


def _route_gardencam_stats(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    stats = get_gardencam_stats(limit=2000)

    # Get current time and define 8 time windows (last 24h + 7 previous days)
    now = datetime.now(timezone.utc)

    # Define 8 windows: today (last 24h), yesterday, day before, etc.
    windows = []
    for i in range(8):
        window_end = now - timedelta(days=i)
        window_start = window_end - timedelta(days=1)
        windows.append({
            'start': window_start,
            'end': window_end,
            'label': f'{window_start.strftime("%Y-%m-%d")} to {window_end.strftime("%Y-%m-%d")}' if i > 0 else 'Last 24 Hours',
            'data': []
        })

    # Group stats into windows
    for item in stats:
        ts_str = item.get('timestamp', '')
        if not ts_str:
            continue

        try:
            # Parse ISO timestamp
            ts = datetime.fromisoformat(ts_str.replace('Z', '+00:00'))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)

            # Find which window this belongs to
            for window in windows:
                if window['start'] <= ts < window['end']:
                    window['data'].append({
                        'timestamp': ts,
                        'timestamp_str': ts.strftime('%H:%M'),
                        'avg_brightness': float(item.get('avg_brightness', 0)),
                        'mode': item.get('mode', 'unknown')
                    })
                    break
        except Exception as e:
            print(f"Error parsing timestamp {ts_str}: {e}")
            continue

    # Sort data within each window by timestamp
    for window in windows:
        window['data'].sort(key=lambda x: x['timestamp'])

    # Calculate summary stats
    total_images = sum(len(w['data']) for w in windows)
    all_modes = [d['mode'] for w in windows for d in w['data']]
    day_count = sum(1 for m in all_modes if m == 'day')
    night_count = sum(1 for m in all_modes if m == 'night')
    stacking_count = sum(1 for m in all_modes if m == 'stacking')
    all_brightness = [d['avg_brightness'] for w in windows for d in w['data']]
    avg_brightness = sum(all_brightness) / len(all_brightness) if all_brightness else 0

    from routes.gardencam import render_gardencam_stats
    summary = {
        'total_images': total_images, 'day_count': day_count,
        'night_count': night_count, 'stacking_count': stacking_count,
        'avg_brightness': avg_brightness
    }
    html += render_gardencam_stats(windows, summary)
    return html


def _route_gardencam_fullres(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1><p>Access denied.</p></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="Garden Camera"'
            }
        }

    # Get image key from query string
    query_params = event.get('queryStringParameters', {}) or {}
    image_key = query_params.get('key', '')

    if image_key:
        timestamp = parse_timestamp_from_key(image_key) or 'Unknown'
        image_url = get_presigned_url(image_key)

        # Fetch stats for this image
        stats = get_image_stats_by_filename(image_key)
        stats_display = format_stats_for_display(stats)

        from routes.gardencam import render_gardencam_fullres
        html += render_gardencam_fullres(timestamp, image_url, stats_display)
    else:
        html += '<h1>Error: No image specified</h1>'
    return html


def _route_gardencam_display(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1><p>Access denied.</p></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="Garden Camera"'
            }
        }

    # Get image key from query string
    query_params = event.get('queryStringParameters', {}) or {}
    image_key = query_params.get('key', '')

    if image_key:
        timestamp = parse_timestamp_from_key(image_key) or 'Unknown'
        image_url = get_presigned_url(image_key)

        # Fetch stats for this image
        stats = get_image_stats_by_filename(image_key)
        stats_display = format_stats_for_display(stats)

        from routes.gardencam import render_gardencam_display
        html += render_gardencam_display(timestamp, image_url, image_key, stats_display)
    else:
        html += '<h1>Error: No image specified</h1>'
    return html


def _route_gardencam_gallery(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1><p>Access denied.</p></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="Garden Camera"'
            }
        }

    # Get query parameters
    query_params = event.get('queryStringParameters', {}) or {}
    week_param = query_params.get('week', '')
    day_param = query_params.get('day', '')

    # Three-level navigation: Weeks → Days → Images
    # OPTIMIZED: Only load S3 data when needed
    if not week_param:
        # Week index - generate deterministically, NO S3 queries
        weeks = generate_week_list()

        from routes.gardencam import render_gallery_week_index
        html += render_gallery_week_index(weeks)

    elif week_param and not day_param:
        # Show days in the selected week - OPTIMIZED: only load images for this week
        current_week_images = get_images_for_week(week_param)

        if not current_week_images:
            html += '<h1>Week not found</h1><p><a href="gallery">Back to Gallery Index</a></p>'
        else:
            # Group week's images by day
            days = group_images_by_days(current_week_images)

            from routes.gardencam import render_gallery_days
            html += render_gallery_days(week_param, days)

    else:
        # Show images for a specific day - OPTIMIZED: only fetch images for this day
        # Extract date from day_param: "2026-02-15 (Saturday)" → "2026-02-15"
        try:
            date_only = day_param.split(' ')[0]  # Get YYYY-MM-DD part
            current_day_images = get_images_for_date(date_only)
        except:
            current_day_images = []

        if not current_day_images:
            html += f'<h1>No images found for {day_param}</h1><p><a href="gallery?week={week_param}">Back to {week_param}</a></p>'
        else:
            # Get days in this week for prev/next navigation
            # Only load week data if needed for navigation
            current_week_images = get_images_for_week(week_param)
            days = group_images_by_days(current_week_images) if current_week_images else []
            day_index = None
            for idx, (day_name, _) in enumerate(days):
                if day_name == day_param:
                    day_index = idx
                    break

            if day_index is None:
                day_index = 0  # Fallback

            # Build navigation links
            prev_link = ''
            next_link = ''
            if day_index > 0:
                prev_day = days[day_index - 1][0]
                prev_link = f'<a href="gallery?week={week_param}&day={prev_day}">← Previous Day</a>'
            if day_index < len(days) - 1:
                next_day = days[day_index + 1][0]
                next_link = f'<a href="gallery?week={week_param}&day={next_day}">Next Day →</a>'

            from routes.gardencam import render_gallery_images_header
            html += render_gallery_images_header(day_param, week_param, prev_link, next_link)

            html += '<div class="thumbnails">'

            displayed_count = 0
            displayed_images = []  # Track displayed images for delta calculation

            for img in current_day_images:
                # Fetch stats for this image
                stats = get_image_stats_by_filename(img['key'])

                # Skip images that don't meet display criteria
                if not should_display_image(stats):
                    continue

                thumb_url = get_presigned_url(img['key'])
                time_only = img['timestamp'].split()[1] if ' ' in img['timestamp'] else img['timestamp']
                stats_display = format_stats_for_display(stats)

                # Calculate time delta from previous displayed image
                time_delta = ""
                if displayed_images:
                    previous_img = displayed_images[-1]
                    time_delta = calculate_time_delta(img['timestamp'], previous_img['timestamp'])
                    if time_delta:
                        time_delta = f"{time_delta} "  # Add space after delta

                html += f'''
                <div class="thumb-container">
                    <a href="display?key={img['key']}">
                        <img src="{thumb_url}" alt="{img['timestamp']}">
                    </a>
                    <div class="thumb-time">{time_delta}{time_only}{stats_display}</div>
                </div>
                '''
                displayed_count += 1
                displayed_images.append(img)

            html += '</div>'
    return html


def _route_gardencam_s3_stats(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1><p>Access denied.</p></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="Garden Camera"'
            }
        }

    # Read cached summary from S3 (updated hourly by gardencam-storage-summary Lambda)
    s3 = s3_client()
    cache_key = "stats/s3-storage-summary.json"
    cache_error = None

    try:
        response = s3.get_object(Bucket=GARDENCAM_BUCKET, Key=cache_key)
        summary = json.loads(response['Body'].read().decode('utf-8'))
    except Exception as e:
        cache_error = str(e)
        summary = None

    if summary:
        # Extract data from cached summary
        total_files = summary.get('total_count', 0)
        total_size_gb = summary.get('total_size_gb', 0)
        costs = summary.get('costs', {})
        storage_cost = costs.get('monthly_storage_cost_usd', 0)
        put_cost = costs.get('monthly_put_cost_usd', 0)
        get_cost = costs.get('monthly_get_cost_usd', 0)
        total_monthly = costs.get('total_monthly_cost_usd', storage_cost)
        yearly_total = costs.get('yearly_total_cost_usd', total_monthly * 12)
        weekly_stats = summary.get('weekly_stats', {})
        generated_at = summary.get('generated_at', 'Unknown')

        # Sort weeks
        sorted_weeks = sorted(weekly_stats.items(), reverse=True)

        # Prepare chart data (last 12 weeks, oldest first)
        chart_weeks = []
        chart_counts = []
        chart_sizes = []

        for week, data in reversed(sorted_weeks[:12]):
            chart_weeks.append(week)
            chart_counts.append(data['count'])
            chart_sizes.append(data.get('size_gb', 0))

        from routes.gardencam import render_s3_stats
        summary_data = {
            'total_files': total_files, 'total_size_gb': total_size_gb,
            'total_monthly': total_monthly, 'yearly_total': yearly_total,
            'storage_cost': storage_cost, 'put_cost': put_cost,
            'get_cost': get_cost, 'generated_at': generated_at
        }
        html += render_s3_stats(summary_data, sorted_weeks, chart_weeks, chart_counts, chart_sizes)
    else:
        from routes.gardencam import render_s3_stats_error
        html += render_s3_stats_error(cache_error)
    return html


def _route_gardencam(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    target = '/skycam' if path == '/gardencam' else f'/{stage}/skycam'
    return {
        'statusCode': 301,
        'body': '',
        'headers': {'Location': target},
    }


def _route_skycam_build_info(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_build_info_page
    _init_theme(THEME_CSS_JS)
    return {'statusCode': 200, 'body': render_build_info_page(),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_skycam_timelapse(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_timelapse_index
    _init_theme(THEME_CSS_JS)
    qs = event.get('queryStringParameters') or {}
    focus = qs.get('date')
    return {'statusCode': 200, 'body': render_timelapse_index(focus_date=focus),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_skycam_timelapse_day(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import render_timelapse_day_fragment
    qs = event.get('queryStringParameters') or {}
    date = (qs.get('date') or '').strip()
    frag = render_timelapse_day_fragment(date) if date else None
    if frag is None:
        return {'statusCode': 400,
                'body': '<p>invalid date</p>',
                'headers': {'Content-Type': 'text/html'}}
    return {'statusCode': 200, 'body': frag,
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_skycam_player_poc(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_player_poc_landing
    _init_theme(THEME_CSS_JS)
    return {'statusCode': 200, 'body': render_player_poc_landing(),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_skycam_player(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_skycam_player
    _init_theme(THEME_CSS_JS)
    qs = event.get('queryStringParameters') or {}
    mvqs = event.get('multiValueQueryStringParameters') or {}
    key = qs.get('key', '')
    src = qs.get('src')
    srcs = mvqs.get('src') if mvqs and len(mvqs.get('src') or []) > 1 else None
    def _f(name):
        v = qs.get(name)
        if v in (None, ''): return None
        try: return float(v)
        except (TypeError, ValueError): return None
    # Parse ?clip=a-b,c-d,... into [(a,b),(c,d),...].
    clip_param = qs.get('clip') or ''
    clips_arg = []
    for piece in clip_param.split(','):
        piece = piece.strip()
        if not piece or '-' not in piece:
            continue
        a, _, b = piece.partition('-')
        try:
            clips_arg.append((float(a), float(b)))
        except ValueError:
            continue
    page = render_skycam_player(key, in_sec=_f('in'), out_sec=_f('out'),
                                src=src, srcs=srcs,
                                clips=clips_arg or None)
    if page is None:
        return {'statusCode': 400,
                'body': '<h1>400</h1><p>Invalid key.</p>',
                'headers': {'Content-Type': 'text/html'}}
    return {'statusCode': 200, 'body': page,
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_skycam(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_gardencam_main
    _init_theme(THEME_CSS_JS)
    html += render_gardencam_main(images=[], image_cards='',
                                   poc_banner_html='')
    return html


def _route_lambda_stats_data(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    all_lambda_metrics = get_all_lambda_metrics(days=30)

    # Calculate aggregated stats
    total_cw_invocations = sum(m['invocations'] for m in all_lambda_metrics.values())
    total_cw_errors = sum(m['errors'] for m in all_lambda_metrics.values())
    total_cw_throttles = sum(m['throttles'] for m in all_lambda_metrics.values())

    # Calculate weighted average duration
    total_duration_weighted = sum(m['avg_duration'] * m['invocations'] for m in all_lambda_metrics.values())
    avg_cw_duration = total_duration_weighted / total_cw_invocations if total_cw_invocations > 0 else 0
    max_cw_duration = max((m['max_duration'] for m in all_lambda_metrics.values()), default=0)

    error_rate = (total_cw_errors / total_cw_invocations * 100) if total_cw_invocations > 0 else 0

    # Free tier usage
    total_gb_seconds = sum(m['gb_seconds'] for m in all_lambda_metrics.values())
    FREE_TIER_REQUESTS = 1_000_000
    FREE_TIER_GB_SECONDS = 400_000
    free_tier = {
        'requests_used': int(total_cw_invocations),
        'requests_limit': FREE_TIER_REQUESTS,
        'requests_pct': round(total_cw_invocations / FREE_TIER_REQUESTS * 100, 3),
        'gb_seconds_used': round(total_gb_seconds, 1),
        'gb_seconds_limit': FREE_TIER_GB_SECONDS,
        'gb_seconds_pct': round(total_gb_seconds / FREE_TIER_GB_SECONDS * 100, 3),
    }

    # Sort functions by invocation count
    sorted_functions = sorted(all_lambda_metrics.items(), key=lambda x: x[1]['invocations'], reverse=True)

    # Load DynamoDB logs for IP/User-Agent and path analysis
    from collections import Counter, defaultdict
    stats = get_lambda_execution_stats()

    ip_data = defaultdict(lambda: {'count': 0, 'paths': Counter(), 'timestamps': [], 'user_agents': Counter()})
    ua_data = Counter()

    for item in stats:
        ip = item.get('ip_address', 'Unknown')
        ua = item.get('user_agent', 'Unknown')
        path_item = item.get('path', 'unknown')
        timestamp = item.get('timestamp', '')

        if ip and ip != 'Unknown':
            ip_data[ip]['count'] += 1
            ip_data[ip]['paths'][path_item] += 1
            ip_data[ip]['user_agents'][ua] += 1
            if timestamp:
                try:
                    ts = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                    ip_data[ip]['timestamps'].append(ts)
                except:
                    pass

        if ua and ua != 'Unknown':
            ua_data[ua] += 1

    # Get geolocation for top IPs (limit to 10 to avoid rate limits)
    import time as time_module
    top_ips = sorted(ip_data.items(), key=lambda x: x[1]['count'], reverse=True)[:10]
    ip_geo_data = []
    country_counts = Counter()

    for ip, data in top_ips:
        time_module.sleep(0.15)  # Rate limit
        geo = get_ip_geolocation(ip)
        top_path = data['paths'].most_common(1)[0] if data['paths'] else ('unknown', 0)
        top_ua = data['user_agents'].most_common(1)[0] if data['user_agents'] else ('Unknown', 0)

        ip_geo_data.append({
            'ip': ip,
            'count': data['count'],
            'country': geo['country'],
            'city': geo['city'],
            'top_path': top_path[0],
            'top_ua': top_ua[0]
        })
        country_counts[geo['country']] += data['count']

    top_uas = ua_data.most_common(10)

    # Path analysis (DynamoDB only, filter out empty paths from backfill)
    path_counts = Counter(item.get('path') for item in stats if item.get('path'))
    total_requests = sum(path_counts.values())
    top_paths = path_counts.most_common(10)

    # Generate histogram data for last 7 days with 28 buckets (6-hour intervals)
    # Aligned to midnight, 6am, noon, 6pm
    now = datetime.utcnow()

    # Find midnight 7 days ago
    seven_days_ago = now - timedelta(days=7)
    midnight_7_days_ago = seven_days_ago.replace(hour=0, minute=0, second=0, microsecond=0)

    bucket_duration = timedelta(hours=6)  # 6-hour buckets: 0-6, 6-12, 12-18, 18-24

    # Create 28 time buckets aligned to 0, 6, 12, 18 hours
    buckets = []
    for i in range(28):
        bucket_start = midnight_7_days_ago + (i * bucket_duration)
        bucket_end = bucket_start + bucket_duration
        # Calculate days ago from the middle of the bucket
        bucket_mid = bucket_start + (bucket_duration / 2)
        days_ago = (now - bucket_mid).total_seconds() / 86400
        buckets.append({
            'start': bucket_start,
            'end': bucket_end,
            'label': f'{days_ago:.1f}',
            'paths': Counter()
        })

    # Assign items to buckets
    for item in stats:
        timestamp_str = item.get('timestamp', '')
        path = item.get('path', '')
        if not timestamp_str or not path:
            continue

        try:
            ts = datetime.fromisoformat(timestamp_str.replace('Z', '+00:00'))
            if ts < midnight_7_days_ago:
                continue  # Skip items older than 7 days (before midnight)

            # Find the correct bucket
            for bucket in buckets:
                if bucket['start'] <= ts < bucket['end']:
                    bucket['paths'][path] += 1
                    break
        except:
            continue

    # Get top 10 paths overall for the legend
    recent_path_counts = Counter()
    for bucket in buckets:
        recent_path_counts.update(bucket['paths'])
    top_recent_paths = [path for path, _ in recent_path_counts.most_common(10)]

    # Prepare histogram data
    histogram_data = {
        'labels': [bucket['label'] for bucket in buckets],
        'datasets': []
    }

    # Create a dataset for each top path
    colors = [
        '#667eea', '#764ba2', '#f093fb', '#4facfe', '#43e97b',
        '#fa709a', '#fee140', '#30cfd0', '#a8edea', '#fed6e3'
    ]

    for i, path in enumerate(top_recent_paths):
        dataset = {
            'label': path if path else '(root)',
            'data': [bucket['paths'].get(path, 0) for bucket in buckets],
            'backgroundColor': colors[i % len(colors)]
        }
        histogram_data['datasets'].append(dataset)

    # Return JSON data
    return {
        'statusCode': 200,
        'body': json.dumps({
            'summary': {
                'total_invocations': int(total_cw_invocations),
                'total_errors': int(total_cw_errors),
                'total_throttles': int(total_cw_throttles),
                'error_rate': round(error_rate, 2),
                'avg_duration': round(avg_cw_duration, 0),
                'max_duration': round(max_cw_duration, 0)
            },
            'free_tier': free_tier,
            'functions': [
                {
                    'name': func_name,
                    'invocations': int(func_metrics['invocations']),
                    'errors': int(func_metrics['errors']),
                    'error_rate': round(func_metrics['error_rate'], 2),
                    'avg_duration': round(func_metrics['avg_duration'], 0),
                    'max_duration': round(func_metrics['max_duration'], 0),
                    'memory_mb': func_metrics['memory_mb'],
                    'gb_seconds': round(func_metrics['gb_seconds'], 1)
                }
                for func_name, func_metrics in sorted_functions
            ],
            'paths': [
                {
                    'path': path,
                    'count': count,
                    'percentage': round((count / total_requests * 100) if total_requests > 0 else 0, 1)
                }
                for path, count in top_paths
            ],
            'ips': ip_geo_data,
            'user_agents': [
                {'user_agent': ua, 'count': count}
                for ua, count in top_uas
            ],
            'histogram': histogram_data
        }),
        'headers': {'Content-Type': 'application/json'}
    }


def _route_lambda_stats(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.lambda_stats import render_lambda_stats_page
    html += render_lambda_stats_page(theme_css_js=THEME_CSS_JS)
    return html


def _route_memspeed_upload(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': json.dumps({'error': 'Unauthorized'}),
            'headers': {
                'Content-Type': 'application/json',
                'WWW-Authenticate': 'Basic realm="memspeed"'
            }
        }

    try:
        body = event.get('body', '{}')
        if event.get('isBase64Encoded', False):
            body = base64.b64decode(body).decode('utf-8')
        data = json.loads(body)
        success, result = save_memspeed_result(data)
        if success:
            return {
                'statusCode': 200,
                'body': json.dumps({'message': 'Upload successful', 'key': result}),
                'headers': {'Content-Type': 'application/json'}
            }
        else:
            return {
                'statusCode': 400,
                'body': json.dumps({'error': result}),
                'headers': {'Content-Type': 'application/json'}
            }
    except json.JSONDecodeError as e:
        return {
            'statusCode': 400,
            'body': json.dumps({'error': f'Invalid JSON: {str(e)}'}),
            'headers': {'Content-Type': 'application/json'}
        }


def _route_memspeed_download(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': json.dumps({'error': 'Unauthorized'}),
            'headers': {
                'Content-Type': 'application/json',
                'WWW-Authenticate': 'Basic realm="memspeed"'
            }
        }

    query_params = event.get('queryStringParameters', {}) or {}
    filename = query_params.get('file', '')
    if not filename:
        return {
            'statusCode': 400,
            'body': json.dumps({'error': 'Missing file parameter'}),
            'headers': {'Content-Type': 'application/json'}
        }

    key = f"{MEMSPEED_DOWNLOADS_PREFIX}{filename}"
    url = get_memspeed_download_url(key)
    if url:
        return {
            'statusCode': 302,
            'body': '',
            'headers': {'Location': url}
        }
    else:
        return {
            'statusCode': 404,
            'body': json.dumps({'error': 'File not found'}),
            'headers': {'Content-Type': 'application/json'}
        }


def _route_memspeed_data(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': json.dumps({'error': 'Unauthorized'}),
            'headers': {
                'Content-Type': 'application/json',
                'WWW-Authenticate': 'Basic realm="memspeed"'
            }
        }

    results = get_memspeed_results()
    # Remove internal _key field
    for r in results:
        r.pop('_key', None)

    return {
        'statusCode': 200,
        'body': json.dumps({'results': results}),
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*'
        }
    }


def _route_memspeed(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1><p>Access denied.</p></body></html>',
            'headers': {
                'Content-Type': 'text/html',
                'WWW-Authenticate': 'Basic realm="memspeed"'
            }
        }

    results = get_memspeed_results()
    downloads = get_memspeed_downloads()
    html += render_memspeed_page(results, downloads)
    return html


def _route_rcr(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 302,
        'headers': {'Location': 'https://k7jrsyq5zi2jexqbrt27zi4nbi0munoe.lambda-url.eu-west-1.on.aws/'},
        'body': ''
    }


def _route_us_vs_the_machines(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 302,
        'headers': {'Location': 'https://s3fsc6zzxyablo26kgpwcuhh3m0dqphd.lambda-url.eu-west-1.on.aws/'},
        'body': ''
    }


def _route_gotg_manifest_json(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    manifest = json.dumps({
        "name": "Götterdämmerung on the Go",
        "short_name": "GotG",
        "start_url": "/gotg",
        "display": "standalone",
        "background_color": "#000000",
        "theme_color": "#000000",
        "icons": [
            {"src": "https://s3-eu-west-1.amazonaws.com/www.petergrecian.co.uk/assets/gotg/icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any"},
            {"src": "https://s3-eu-west-1.amazonaws.com/www.petergrecian.co.uk/assets/gotg/icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any"},
            {"src": "https://s3-eu-west-1.amazonaws.com/www.petergrecian.co.uk/assets/gotg/icon-maskable-192.png", "sizes": "192x192", "type": "image/png", "purpose": "maskable"},
            {"src": "https://s3-eu-west-1.amazonaws.com/www.petergrecian.co.uk/assets/gotg/icon-maskable-512.png", "sizes": "512x512", "type": "image/png", "purpose": "maskable"}
        ]
    })
    return {
        'statusCode': 200,
        'body': manifest,
        'headers': {'Content-Type': 'application/manifest+json'}
    }


def _route_gotg(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 200,
        'body': render_gotg_page(),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_stereo(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    qs = event.get('queryStringParameters', {}) or {}
    return {
        'statusCode': 200,
        'body': render_stereo_page(
            img_param=qs.get('img'),
            video_param=qs.get('video'),
            svideo_param=qs.get('svideo'),
            place_param=qs.get('place'),
            videos_param=qs.get('videos'),
            beauty_param=qs.get('beauty'),
        ),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_stereo_nav(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    import json as _j
    from routes.stereo import get_neighbours
    qs = event.get('queryStringParameters', {}) or {}
    img_param = qs.get('img', '')
    return {
        'statusCode': 200,
        'body': _j.dumps(get_neighbours(img_param)),
        'headers': {
            'Content-Type': 'application/json',
            'Access-Control-Allow-Origin': '*',
        }
    }


def _route_manim(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {
        'statusCode': 200,
        'body': render_manim_page(),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_pi_fleet(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    pis = get_pi_fleet_status()
    html += render_pi_fleet_page(pis)
    return html


def _route_t3(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    api_key = TFL_API_KEY

    # Get stop parameter (default to parklands)
    query_params = event.get('queryStringParameters', {}) or {}
    stop = query_params.get('stop', 'parklands').lower()
    if stop not in T3_STOPS:
        stop = 'parklands'

    arrivals, error = t3_fetch_arrivals(api_key, stop)

    # Check if JSON is requested
    headers = event.get('headers', {}) or {}
    accept = headers.get('Accept', headers.get('accept', 'text/html'))

    if 'application/json' in accept:
        # Return JSON for API consumers (e.g., Android app)
        duration_ms = (time.time() - start_time) * 1000
        ip = headers.get('X-Forwarded-For', headers.get('x-forwarded-for', 'Unknown'))
        user_agent = headers.get('User-Agent', headers.get('user-agent', 'Unknown'))
        log_execution_metrics(context, duration_ms, path, ip, user_agent)

        if error:
            return {
                'statusCode': 500,
                'body': json.dumps({'error': error}),
                'headers': {
                    'Content-Type': 'application/json',
                    'Access-Control-Allow-Origin': '*'
                }
            }
        return {
            'statusCode': 200,
            'body': t3_format_json(arrivals, stop),
            'headers': {
                'Content-Type': 'application/json',
                'Access-Control-Allow-Origin': '*'
            }
        }

    # Return HTML for browsers
    if error:
        return {
            'statusCode': 502,
            'body': f'<html><body style="font-family:sans-serif;padding:2rem"><h1>T3 Error</h1><p>{error}</p></body></html>',
            'headers': {'Content-Type': 'text/html; charset=utf-8'}
        }
    html += t3_format_html(arrivals)
    return html


def _route_springcam(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    images = get_latest_springcam_images(3)
    if images:
        from routes.camera import render_camera_latest
        html += render_camera_latest('Spring Camera', images, theme_css_js=THEME_CSS_JS,
                                     gallery_path='springcam/gallery', fullres_path='springcam/fullres',
                                     videos_path='springcam/videos')
    else:
        return {
            'statusCode': 502,
            'body': '<html><body style="font-family:sans-serif;padding:2rem"><h1>Spring Camera</h1><p>No images yet.</p></body></html>',
            'headers': {'Content-Type': 'text/html; charset=utf-8'}
        }
    return html


def _route_springcam_gallery(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    day_param = query_params.get('day', '')
    week_param = query_params.get('week', '')
    month_param = query_params.get('month', '')
    year_param = query_params.get('year', '')
    page_param = int(query_params.get('page', '1'))
    per_page = 20

    if year_param:
        # Year view: list months
        months = _months_in_year(year_param, SPRINGCAM_EARLIEST_DATE)
        # One listing for the whole year; this used to be one
        # S3 round trip per day and timed the Lambda out (503).
        counts = count_images_by_date('springcam', year_param)
        months_with_counts = []
        for m in reversed(months):
            days = _days_in_month(m, SPRINGCAM_EARLIEST_DATE)
            count = sum(counts.get(d, 0) for d in days)
            if count > 0:
                months_with_counts.append((m, count))
        from routes.camera import render_gallery_year
        html += render_gallery_year('Spring Camera', year_param, months_with_counts,
                                    gallery_path='gallery', latest_path='../springcam')

    elif month_param:
        # Month view: weeks with their days
        weeks = _weeks_in_month(month_param, SPRINGCAM_EARLIEST_DATE)
        counts = count_images_by_date('springcam', month_param)
        weeks_with_days = []
        for w in reversed(weeks):
            w_days = _days_in_week(w, SPRINGCAM_EARLIEST_DATE)
            # Filter to only days in this month
            w_days = [d for d in w_days if d[:7] == month_param]
            day_counts = []
            for d in reversed(w_days):
                count = counts.get(d, 0)
                if count > 0:
                    day_counts.append((d, count))
            if day_counts:
                weeks_with_days.append((w, day_counts))
        from routes.camera import render_gallery_month
        html += render_gallery_month('Spring Camera', month_param, weeks_with_days,
                                      gallery_path='gallery', latest_path='../springcam',
                                      year_str=month_param[:4])

    elif week_param:
        # Week view: list days in this week
        w_days = _days_in_week(week_param, SPRINGCAM_EARLIEST_DATE)
        # A week can straddle a month boundary: one listing each.
        counts = {}
        for _period in sorted({d[:7] for d in w_days}):
            counts.update(count_images_by_date('springcam', _period))
        days_with_counts = []
        for d in reversed(w_days):
            count = counts.get(d, 0)
            if count > 0:
                days_with_counts.append((d, count))
        # Determine month for zoom-out (use the Thursday of the week for ISO month)
        from datetime import date as _date
        iso_year, iso_week = int(week_param[:4]), int(week_param.split('W')[1])
        thursday = _date.fromisocalendar(iso_year, iso_week, 4)
        month_str = thursday.strftime('%Y-%m')
        from routes.camera import render_gallery_week
        html += render_gallery_week('Spring Camera', week_param, days_with_counts,
                                     gallery_path='gallery', latest_path='../springcam',
                                     month_str=month_str)

    else:
        # Day view (default: today)
        if not day_param:
            day_param = _today_london()
        all_day_images = get_springcam_images_for_date(day_param)
        total = len(all_day_images)
        total_pages = max(1, math.ceil(total / per_page))
        page_param = max(1, min(page_param, total_pages))
        page_images = all_day_images[(page_param - 1) * per_page : page_param * per_page]
        week_iso = _iso_week_for_date(day_param)
        from routes.camera import render_gallery_day
        html += render_gallery_day(
            'Spring Camera', day_param, page_images,
            page=page_param, total_pages=total_pages, total_images=total,
            thumb_key_fn=springcam_thumb_key,
            gallery_path='gallery', latest_path='../springcam', fullres_path='../springcam/fullres',
            week_iso=week_iso,
        )
    return html


def _route_springcam_videos(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    s3 = s3_client()
    videos = []
    try:
        paginator = s3.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix='springcam/videos/'):
            for obj in page.get('Contents', []):
                key = obj['Key']
                if not key.endswith('.mp4'):
                    continue
                basename = key.rsplit('/', 1)[-1].replace('.mp4', '')
                videos.append({
                    'key': key,
                    'url': f"play?key={key}",
                    'size_mb': obj['Size'] / 1048576,
                    'label': basename,
                    'is_daily': False,
                })
    except Exception as e:
        print(f"Error listing springcam videos: {e}")

    from routes.camera import render_videos_day
    html += render_videos_day('Spring Camera', _today_london(), videos,
                               latest_path='../springcam', gallery_path='gallery',
                               videos_path='videos', week_iso=_iso_week_for_date(_today_london()))
    return html


def _route_springcam_play(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    video_key = query_params.get('key', '')
    s3 = s3_client()

    try:
        s3.head_object(Bucket=GARDENCAM_BUCKET, Key=video_key)
        video_url = s3.generate_presigned_url(
            'get_object', Params={'Bucket': GARDENCAM_BUCKET, 'Key': video_key},
            ExpiresIn=stable_expires(7200))
        basename = video_key.rsplit('/', 1)[-1].replace('.mp4', '')
        from routes.camera import render_skycam_player
        html += render_skycam_player(video_url, basename, hours=[])
    except Exception as e:
        print(f"Error loading springcam video: {e}")
        html += '<p style="color:#888; text-align:center; margin-top:3rem;">Video not found.</p>'
    return html


def _route_springcam_fullres(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    params = event.get('queryStringParameters') or {}
    image_key = params.get('key', '')
    if image_key:
        image_url = get_presigned_url(image_key)
        ts = parse_timestamp_from_key(image_key) or image_key
        from routes.camera import render_camera_fullres
        html += render_camera_fullres('Spring Camera', image_url, ts,
                                      latest_path='../springcam', gallery_path='gallery')
    else:
        html += '<p>No image specified.</p>'
    return html


def _astro_sitrep_inputs():
    """(sitrep, stops_by_cam, median_by_cam) for the /astro hub and
    /astro/brightness-history, fetched from S3 in parallel."""
    # Sitrep: astro-pipeline's state/pipeline/sitrep.json plus each nightly
    # camera's index.json (for per-night darkness). Fetched in parallel; any
    # failure degrades to a "not available" line, never a broken hub.
    from routes.astro import SITREP_INDEX
    from concurrent.futures import ThreadPoolExecutor

    def _get_json(key):
        try:
            body = s3_client().get_object(Bucket=ASTRO_BUCKET, Key=key)['Body'].read()
            return json.loads(body)
        except Exception:
            return None
    keys = ['state/pipeline/sitrep.json'] + list(SITREP_INDEX.values())
    with ThreadPoolExecutor(max_workers=len(keys)) as pool:
        got = dict(zip(keys, pool.map(_get_json, keys)))
    stops_by_cam, median_by_cam = {}, {}
    for cam, key in SITREP_INDEX.items():
        idx = got.get(key) or {}
        # dark_stops is on the charts' basis (above the black level, as
        # SKY_MAG is); 'stops' subtracts the pedestal and reads brighter.
        # No fallback: the old figure would put the lines in the wrong place.
        stops_by_cam[cam] = {n['night']: n['dark_stops'] for n in idx.get('nights', [])
                             if n.get('night') and not n.get('excluded')
                             and isinstance(n.get('dark_stops'), (int, float))}
        # The long chart's line: the median over the dark hours, which shows
        # cloud; the darkest 10 minutes (dark_stops) barely does (Peter 12-13).
        median_by_cam[cam] = {n['night']: n['dark_median_stops'] for n in idx.get('nights', [])
                              if n.get('night') and not n.get('excluded')
                              and isinstance(n.get('dark_median_stops'), (int, float))}
    return got.get('state/pipeline/sitrep.json'), stops_by_cam, median_by_cam


def _route_astro_hardware(rq):
    """The machines behind the cameras (Peter 2027-01-01)."""
    from routes.astro import render_astro_hardware
    return {'statusCode': 200,
            'body': render_astro_hardware(theme_css_js=THEME_CSS_JS),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


# The Pi with two cameras used to have joint pages; each camera has its own
# now, nights included (Peter 2027-01-01). The joint pages' nights, weeks and
# months were the wide camera's list, so that is where their old links go.
_ECLIPTICAM_OLD = re.compile(
    r'/astro/eclipticam(/night/\d{4}-\d{2}-\d{2}(?:/player)?'
    r'|/week/\d{4}-\d{2}-\d{2}|/month/\d{4}-\d{2}|/all|/nights|/dark|/results)?/?$')


def _route_astro_eclipticam_moved(rq):
    rest = _ECLIPTICAM_OLD.search(rq.route).group(1)
    if rest == '/results':
        rest = ''
    to = '/astro#cameras' if rest is None else f'/astro/eclipticam/v3w{rest}'
    return {'statusCode': 302, 'body': '', 'headers': {'Location': to}}


def _route_astro_brightness_history(rq):
    """The long darkness charts, moved off the hub to their own page (Peter 12-28)."""
    from routes.astro import brightness_history_charts, render_brightness_history
    sitrep, stops_by_cam, median_by_cam = _astro_sitrep_inputs()
    try:
        charts = brightness_history_charts(sitrep, stops_by_cam, datetime.now(timezone.utc),
                                           median_by_cam=median_by_cam)
    except Exception as e:
        print(f"astro brightness history render failed: {e}")
        charts = ''
    return {
        'statusCode': 200,
        'body': render_brightness_history(theme_css_js=THEME_CSS_JS, charts_html=charts),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_astro(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.astro import render_astro_hub
    # How dark last night was is the news, so astrocam's chart leads the hub.
    dark_chart_url = None
    try:
        s3_client().head_object(Bucket=ASTRO_BUCKET,
                                Key='astrocam/brightness-combined.png')
        dark_chart_url = get_presigned_url('astrocam/brightness-combined.png',
                                           bucket=ASTRO_BUCKET)
    except Exception:
        pass
    from routes.astro import render_sitrep
    sitrep, stops_by_cam, median_by_cam = _astro_sitrep_inputs()
    try:
        sitrep_html = render_sitrep(sitrep, stops_by_cam,
                                    datetime.now(timezone.utc), median_by_cam=median_by_cam)
    except Exception as e:
        print(f"astro sitrep render failed: {e}")
        sitrep_html = ''
    return {
        'statusCode': 200,
        'body': render_astro_hub(theme_css_js=THEME_CSS_JS,
                                 dark_chart_url=dark_chart_url,
                                 sitrep_html=sitrep_html),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _latest_fan(prefix, look=12):
    """Newest night under <prefix>/nights/ with a fan-labelled.jpg: (night, web, full)."""
    s3 = s3_client()
    nights = []
    for page in s3.get_paginator('list_objects_v2').paginate(
            Bucket=ASTRO_BUCKET, Prefix=f'{prefix}/nights/', Delimiter='/'):
        nights += [c['Prefix'].rstrip('/').rsplit('/', 1)[1]
                   for c in page.get('CommonPrefixes', [])]
    for n in sorted(nights, reverse=True)[:look]:
        keys = {o['Key'].rsplit('/', 1)[1] for o in s3.list_objects_v2(
            Bucket=ASTRO_BUCKET, Prefix=f'{prefix}/nights/{n}/fan').get('Contents', [])}
        if 'fan-labelled.jpg' in keys:
            full = get_presigned_url(f'{prefix}/nights/{n}/fan-labelled.jpg', bucket=ASTRO_BUCKET)
            web = (get_presigned_url(f'{prefix}/nights/{n}/fan-labelled-web.jpg', bucket=ASTRO_BUCKET)
                   if 'fan-labelled-web.jpg' in keys else full)
            return n, web, full
    return None, None, None


def _route_astro_latest_moved(rq):
    """/astro/latest became /astro/big-picture (Peter 2026-12-30). The
    browser keeps a #fragment across a redirect, so old #all links land."""
    return {'statusCode': 301, 'body': '',
            'headers': {'Location': '/astro/big-picture'}}


def _route_astro_latest(rq):
    """/astro/big-picture: the newest whole-night fan from each camera, and all together."""
    from routes.astro import render_astro_latest, LATEST_FAN_CAMERAS
    from concurrent.futures import ThreadPoolExecutor
    with ThreadPoolExecutor(4) as ex:
        found = list(ex.map(lambda c: _latest_fan(c[0]), LATEST_FAN_CAMERAS))
    fans = [(title, blurb, n, (page.format(n=n) if n else None), web, full)
            for (_, title, page, blurb), (n, web, full) in zip(LATEST_FAN_CAMERAS, found)]
    together = None
    try:
        s3 = s3_client()
        meta = json.loads(s3.get_object(Bucket=ASTRO_BUCKET, Key='site/latest-fans-together.json')['Body'].read())
        full = get_presigned_url('site/latest-fans-together.jpg', bucket=ASTRO_BUCKET)
        web = get_presigned_url('site/latest-fans-together-web.jpg', bucket=ASTRO_BUCKET)
        together = (web, full, __import__('html').escape(meta.get('caption', '')))
    except Exception:
        pass
    return {
        'statusCode': 200,
        'body': render_astro_latest(theme_css_js=THEME_CSS_JS, fans=fans, together=together),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_astro_project(rq):
    """/astro/project: the project explained (article, also on Medium)."""
    from routes.astro import render_astro_project
    urls = {}
    for name in ('startrails', 'deep', 'detail'):
        try:
            urls[name] = get_presigned_url(f'site/project-{name}.jpg',
                                           bucket=ASTRO_BUCKET)
        except Exception:
            urls[name] = None
    ba = {}
    for kind in ('close', 'wide'):
        for step in ('1', '3', '10', '30', 'night'):
            try:
                ba[f'{kind}-{step}'] = get_presigned_url(
                    f'site/project-ba-{kind}-{step}.jpg', bucket=ASTRO_BUCKET)
            except Exception:
                pass
    for step in ('f1', 'p25', 'p50', 'p75', 'night'):
        try:
            ba[f'fan-{step}'] = get_presigned_url(
                f'site/project-fan-{step}.jpg', bucket=ASTRO_BUCKET)
        except Exception:
            pass
    return {
        'statusCode': 200,
        'body': render_astro_project(theme_css_js=THEME_CSS_JS,
                                     startrails_url=urls['startrails'],
                                     deep_url=urls['deep'],
                                     detail_url=urls['detail'],
                                     ba_urls=ba),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_x48(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.astro import render_colour_max_test
    img_names = [
        'astrocam_2026-08-22_1_raw_lum.jpg',
        'astrocam_2026-08-22_2_ratio_mean.jpg',
        'astrocam_2026-08-22_3_ratio_median.jpg',
        'astrocam_2026-08-22_4_diff_median.jpg',
        'astrocam_2026-08-22_lum_keyed.jpg',
        'astrocam_2026-08-22_per_channel.jpg',
        'astrocam_2026-08-22_mono.jpg',
        'canon_2026-08-10_lum_keyed.jpg',
        'canon_2026-08-10_per_channel.jpg',
        'canon_2026-08-10_mono.jpg',
        'eclipticam-v3w_2026-08-22_1_raw_lum.jpg',
        'eclipticam-v3w_2026-08-22_2_ratio_mean.jpg',
        'eclipticam-v3w_2026-08-22_3_ratio_median.jpg',
        'eclipticam-v3w_2026-08-22_4_diff_median.jpg',
        'eclipticam-v3w_2026-08-22_lum_keyed.jpg',
        'eclipticam-v3w_2026-08-22_per_channel.jpg',
        'eclipticam-v3w_2026-08-22_mono.jpg',
    ]
    urls = {name: get_presigned_url(f'test/colour-max/{name}', expires_in=86400, bucket=ASTRO_BUCKET)
            for name in img_names}
    return {
        'statusCode': 200,
        'body': render_colour_max_test(theme_css_js=THEME_CSS_JS, urls=urls),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_x49(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    import json as _json
    m = re.search(r'/astro/(?:photos|showcase)(?:/([a-z0-9-]+))?/?$', path)
    slug = m.group(1)
    from routes.astro_showcase import (
        render_astro_showcase_gallery,
        render_astro_showcase_detail,
        showcase_category_counts,
    )
    items = []
    try:
        s3 = s3_client()
        obj = s3.get_object(Bucket=ASTRO_BUCKET, Key='showcase/index.json')
        items = _json.loads(obj['Body'].read()).get('items', []) or []
    except Exception as e:
        print(f"showcase: no manifest ({e})")

    # Check if slug matches a specific photo ID
    item_by_id = {e.get('id'): (idx, e) for idx, e in enumerate(items) if e.get('id')}
    if slug and slug in item_by_id:
        idx, item = item_by_id[slug]
        item_copy = dict(item)
        item_copy['image_url'] = (get_presigned_url(item_copy['image_key'],
                                                    bucket=ASTRO_BUCKET)
                                  if item_copy.get('image_key') else None)
        item_copy['thumb_url'] = (get_presigned_url(item_copy['thumb_key'],
                                                    bucket=ASTRO_BUCKET)
                                  if item_copy.get('thumb_key') else None)
        prev_item = items[idx - 1] if idx > 0 else None
        next_item = items[idx + 1] if idx + 1 < len(items) else None
        return {
            'statusCode': 200,
            'body': render_astro_showcase_detail(
                theme_css_js=THEME_CSS_JS,
                item=item_copy,
                prev_item=prev_item,
                next_item=next_item,
            ),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}
        }

    # Category filter or full gallery
    counts = showcase_category_counts(items)
    known_cats = {c[0] for c in counts}
    if slug and slug not in known_cats:
        return {'statusCode': 302,
                'headers': {'Location': '/astro/photos'}, 'body': ''}

    selected_cat = slug if slug in known_cats else None
    shown = [e for e in items
             if not selected_cat or (e.get('category') or 'other') == selected_cat]
    for e in shown:
        e['image_url'] = (get_presigned_url(e['image_key'],
                                            bucket=ASTRO_BUCKET)
                          if e.get('image_key') else None)
        e['thumb_url'] = (get_presigned_url(e['thumb_key'],
                                            bucket=ASTRO_BUCKET)
                          if e.get('thumb_key') else None)
    return {
        'statusCode': 200,
        'body': render_astro_showcase_gallery(
            theme_css_js=THEME_CSS_JS,
            items=shown,
            counts=counts,
            selected=selected_cat,
        ),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_x50(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    import json as _json
    m = re.search(r'/astro/transients(?:/([a-z0-9-]+))?/?$', path)
    selected = m.group(1)
    from routes.astro import (render_astro_transients,
                              render_astro_transient_detail,
                              transient_category_counts)
    items = []
    try:
        s3 = s3_client()
        obj = s3.get_object(Bucket=ASTRO_BUCKET, Key='transients/index.json')
        items = _json.loads(obj['Body'].read()).get('items', []) or []
    except Exception as e:
        print(f"transients: no manifest ({e})")

    # 1. Check if selected slug matches an individual picture ID
    item_by_id = {e.get('id'): (idx, e) for idx, e in enumerate(items) if e.get('id')}
    if selected and selected in item_by_id:
        idx, item = item_by_id[selected]
        item_copy = dict(item)
        item_copy['image_url'] = (get_presigned_url(item_copy['image_key'],
                                                    bucket=ASTRO_BUCKET)
                                  if item_copy.get('image_key') else None)
        item_copy['thumb_url'] = (get_presigned_url(item_copy['thumb_key'],
                                                    bucket=ASTRO_BUCKET)
                                  if item_copy.get('thumb_key') else None)
        # an article entry: a video (image_key is then its poster) and figures
        item_copy['video_url'] = (get_presigned_url(item_copy['video_key'],
                                                    bucket=ASTRO_BUCKET)
                                  if item_copy.get('video_key') else None)
        item_copy['figures'] = [dict(f, url=get_presigned_url(f['key'], bucket=ASTRO_BUCKET))
                                for f in (item_copy.get('figures') or []) if f.get('key')]
        prev_item = items[idx - 1] if idx > 0 else None
        next_item = items[idx + 1] if idx + 1 < len(items) else None
        return {
            'statusCode': 200,
            'body': render_astro_transient_detail(
                theme_css_js=THEME_CSS_JS,
                item=item_copy,
                prev_item=prev_item,
                next_item=next_item,
            ),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}
        }

    # 2. Category filter or full collection
    counts = transient_category_counts(items)
    known = {c[0] for c in counts}
    if selected and selected not in known:
        return {'statusCode': 302,
                'headers': {'Location': '/astro/transients'}, 'body': ''}
    shown = [e for e in items
             if not selected or (e.get('category') or 'other') == selected]
    for e in shown:
        e['image_url'] = (get_presigned_url(e['image_key'],
                                            bucket=ASTRO_BUCKET)
                          if e.get('image_key') else None)
        e['thumb_url'] = (get_presigned_url(e['thumb_key'],
                                            bucket=ASTRO_BUCKET)
                          if e.get('thumb_key') else None)
    return {
        'statusCode': 200,
        'body': render_astro_transients(theme_css_js=THEME_CSS_JS,
                                        items=shown, counts=counts,
                                        selected=selected),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_x56(rq):
    """/astro/notes, /astro/notes/<instrument>, /astro/notes/<entry-id>.

    One S3 get for the manifest, then presign only what is drawn: thumbnails
    on the index, full figures on an entry. Same discipline as the transients
    gallery and the calendar's manifest fast path.
    """
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    import json as _json
    m = re.search(r'/astro/notes(?:/([a-z0-9-]+))?/?$', path)
    selected = m.group(1)
    from routes.astro import (render_astro_notes, render_astro_note_detail,
                              note_instrument_counts)
    items = []
    try:
        s3 = s3_client()
        obj = s3.get_object(Bucket=ASTRO_BUCKET, Key='notes/index.json')
        items = _json.loads(obj['Body'].read()).get('items', []) or []
    except Exception as e:
        print(f"notes: no manifest ({e})")

    # 1. An entry id wins over an instrument slug.
    by_id = {e.get('id'): (i, e) for i, e in enumerate(items) if e.get('id')}
    if selected and selected in by_id:
        idx, item = by_id[selected]
        item = dict(item)
        item['figures'] = [
            dict(f, url=get_presigned_url(f['key'], bucket=ASTRO_BUCKET),
                 **({'video_url': get_presigned_url(f['video_key'],
                                                    bucket=ASTRO_BUCKET)}
                    if f.get('video_key') else {}))
            for f in (item.get('figures') or []) if f.get('key')]
        return {
            'statusCode': 200,
            'body': render_astro_note_detail(
                theme_css_js=THEME_CSS_JS,
                item=item,
                prev_item=items[idx - 1] if idx > 0 else None,
                next_item=items[idx + 1] if idx + 1 < len(items) else None),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}
        }

    # A note merged into another keeps its address: it follows the content
    # (Peter 12-28: Newton's rings went into the rings investigation).
    if selected in NOTE_MOVED:
        return {'statusCode': 301,
                'headers': {'Location': f'/astro/notes/{NOTE_MOVED[selected]}'}, 'body': ''}

    # 2. Instrument filter, or the whole logbook.
    counts = note_instrument_counts(items)
    known = {c[0] for c in counts}
    if selected and selected not in known:
        return {'statusCode': 302,
                'headers': {'Location': '/astro/notes'}, 'body': ''}
    shown = [dict(e) for e in items
             if not selected or (e.get('instrument') or 'other') == selected]
    for e in shown:
        if e.get('thumb_key'):
            e['thumb_url'] = get_presigned_url(e['thumb_key'],
                                               bucket=ASTRO_BUCKET)
    return {
        'statusCode': 200,
        'body': render_astro_notes(theme_css_js=THEME_CSS_JS, items=shown,
                                   counts=counts, selected=selected),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


# Notes taken into another note, old id -> the note that holds them now.
NOTE_MOVED = {'2026-10-10-astrocam-rings': '2026-10-21-astrocam-rings-not-the-glass'}


def _route_x57(rq):
    """/astro/<instrument> for instruments with a page of their own.

    Reads the notes manifest only to list that instrument's entries; the
    page still renders (with an empty notes list) if the manifest is absent,
    because the instrument facts are not in it.
    """
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    import json as _json
    from routes.astro import render_astro_instrument, INSTRUMENT_SPECS
    m = re.search(r'/astro/([a-z0-9-]+)/?$', path)
    slug = m.group(1)
    if slug not in INSTRUMENT_SPECS:
        return {'statusCode': 302,
                'headers': {'Location': '/astro'}, 'body': ''}
    tag = INSTRUMENT_SPECS[slug].get('note_tag', slug)
    notes = []
    try:
        s3 = s3_client()
        obj = s3.get_object(Bucket=ASTRO_BUCKET, Key='notes/index.json')
        notes = [e for e in (_json.loads(obj['Body'].read()).get('items')
                             or [])
                 if (e.get('instrument') or '') == tag]
    except Exception as e:
        print(f"instrument {slug}: no notes manifest ({e})")
    # A rig photo, if the spec declares one. Presigned like every other
    # astro image; a failure here costs the figure, not the page.
    photo_url = None
    photo = INSTRUMENT_SPECS[slug].get('photo') or {}
    if photo.get('key'):
        try:
            photo_url = get_presigned_url(photo['key'], bucket=ASTRO_BUCKET)
        except Exception as e:
            print(f"instrument {slug}: no photo ({e})")
    history_photo_url = None
    hp = INSTRUMENT_SPECS[slug].get('history_photo') or {}
    if hp.get('key'):
        try:
            history_photo_url = get_presigned_url(hp['key'],
                                                  bucket=ASTRO_BUCKET)
        except Exception as e:
            print(f"instrument {slug}: no history photo ({e})")
    marks = []
    for m in INSTRUMENT_SPECS[slug].get('history_marks') or []:
        try:
            marks.append(dict(m, url=get_presigned_url(m['key'],
                                                       bucket=ASTRO_BUCKET)))
        except Exception as e:
            print(f"instrument {slug}: no mark photo ({e})")
    return {
        'statusCode': 200,
        'body': render_astro_instrument(theme_css_js=THEME_CSS_JS,
                                        slug=slug, notes=notes,
                                        photo_url=photo_url,
                                        history_photo_url=history_photo_url,
                                        history_marks=marks),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_x51(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    m = re.search(r'/astro/storage/(\d{4}-\d{2})', path)
    month = m.group(1) if m else None
    qp = event.get('queryStringParameters', {}) or {}
    show_all = str(qp.get('all', '')).lower() in ('1', 'true', 'yes')
    from routes.astro import render_astro_storage
    capacity, inventory = get_astro_storage_data()
    return {
        'statusCode': 200,
        'body': render_astro_storage(theme_css_js=THEME_CSS_JS,
                                     capacity=capacity, inventory=inventory,
                                     month=month, show_all=show_all),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_x52(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.astro import render_astro_disks
    capacity, inventory = get_astro_storage_data()
    return {
        'statusCode': 200,
        'body': render_astro_disks(theme_css_js=THEME_CSS_JS,
                                   capacity=capacity, inventory=inventory),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}
    }


def _route_astro_starcam(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    return {'statusCode': 302, 'headers': {'Location': '/starcam'}, 'body': ''}


def _route_x54(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    m = re.search(
        r'/astro/(astrocam|canon|firstscope|eclipticam(?:-v1|-v3w|/v3w|/hq16|/v1))/night/(\d{4}-\d{2}-\d{2})/player/?$',
        path)
    camera, night = m.group(1).replace('/', '-'), m.group(2)
    # The night PAGE is addressed by the logical camera ('eclipticam') and
    # links here with that same name, but S3 was split by the
    # unify-cameras change into PHYSICAL prefixes (eclipticam-v3w /
    # eclipticam-v1). Listing 'eclipticam/nights/<n>/' therefore hit the
    # dead PRE-SPLIT prefix (last data 2026-06-16, filenames like
    # v3w_sweep-diff.mp4) and reported "no mp4s for this night yet" on
    # nights that had eight. Resolve logical -> physical the same way the
    # camera page does, and search every section so a night published by
    # only one sub-camera still plays.
    player_prefixes = {
        'astrocam': ['astrocam'],
        'canon': ['canon'],
        'firstscope': ['xoverpi'],
    }.get(camera, [camera])
    try:
        s3 = s3_client()
        mp4_keys = []
        for pfx in player_prefixes:
            listing = s3.list_objects_v2(
                Bucket=ASTRO_BUCKET, Prefix=f'{pfx}/nights/{night}/')
            for item in listing.get('Contents', []) or []:
                k = item['Key']
                if not k.endswith('.mp4'):
                    continue
                mp4_keys.append(k)
        # Prefer the -web encode of each sweep and drop the full-res twin:
        # publish-night-cam builds sweep-<n>-web.mp4 (1280-wide, denoised,
        # +faststart, ~4MB) precisely so the site serves that, keeping the
        # full-res as the download/archive copy. Listing both put every
        # clip in the player twice, full-res first: a 162MB file whose
        # moov atom is at the END, so it cannot start until fully loaded.
        web_stems = {k[:-len('-web.mp4')] for k in mp4_keys
                     if k.endswith('-web.mp4')}
        mp4_keys = [k for k in mp4_keys
                    if k.endswith('-web.mp4') or k[:-4] not in web_stems]
        # Order: night-root deliverables first (they're the "story of
        # the night"), then experiments alphabetically.
        mp4_keys.sort(
            key=lambda k: (1 if '/experiments/' in k else 0, k))
        urls = [get_presigned_url(k, bucket=ASTRO_BUCKET)
                for k in mp4_keys]
        if not urls:
            return {'statusCode': 404,
                    'body': '<p>no mp4s for this night yet</p>',
                    'headers': {'Content-Type': 'text/html'}}
        # The underlying render_skycam_player relies on CSS variables
        # (--bg, --text, --accent, --divider) injected via _init_theme.
        # Without this the HUD text disappears (text colour unset →
        # black on dark overlay) and the timeline bar vanishes
        # (background unset → transparent on white body).
        from routes.gardencam import _init_theme
        from routes.astro import render_astro_player
        _init_theme(THEME_CSS_JS)
        page = render_astro_player(camera=camera, night=night,
                                   sources=urls)
        return {'statusCode': 200, 'body': page,
                'headers': {'Content-Type': 'text/html; charset=utf-8'}}
    except Exception as e:
        return {'statusCode': 500,
                'body': f'<p>error: {e}</p>',
                'headers': {'Content-Type': 'text/html'}}


def _route_x55(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    import json as _json
    m = re.search(
        r'/astro/(astrocam|eclipticam/(?:v3w|hq16|v1)|canon|firstscope)'
        r'(?:/night/(\d{4}-\d{2}-\d{2})'
        r'|/week/(\d{4}-\d{2}-\d{2})'
        r'|/month/(\d{4}-\d{2})'
        r'|(/all)'
        r'|(/nights)'
        r'|(/dark)'
        r'|/results)?/?$',
        path)
    # The wide camera keeps the key 'eclipticam': its manifest, magnitudes and
    # captions are filed under that name.
    camera = {'eclipticam/v3w': 'eclipticam', 'eclipticam/hq16': 'eclipticam-hq16',
              'eclipticam/v1': 'eclipticam-v1'}.get(m.group(1), m.group(1))
    night = m.group(2)
    want_week, want_month = m.group(3), m.group(4)
    want_all = m.group(5) is not None
    want_index = m.group(6) is not None
    want_dark = m.group(7) is not None
    is_calendar = night is None  # /astro/<cam> alone -> calendar of nights
    titles = {'astrocam': 'Astro Camera', 'eclipticam': 'Ecliptic Camera, wide',
              'eclipticam-hq16': 'Ecliptic Camera, narrow',
              'eclipticam-v1': 'Ecliptic Camera, v1 (retired)',
              'canon': 'EOS Camera', 'firstscope': 'FirstScope'}
    # unify-cameras split: each section is now its own top-level S3
    # camera prefix (eclipticam-v3w / eclipticam-v1) with UN-prefixed
    # filenames (max.jpg, not v3w_max.jpg). astrocam is a single camera.
    # Each entry: (s3_camera_prefix, section_label).
    cam_sections = {
        'astrocam': [('astrocam', None)],
        'canon': [('canon', None)],
        # The page is named for the telescope, S3 for the camera's config.
        'firstscope': [('xoverpi', None)],
        'eclipticam': [('eclipticam-v3w', None)],
        'eclipticam-hq16': [('eclipticam-hq16', None)],
        'eclipticam-v1': [('eclipticam-v1', None)],
    }[camera]
    # The camera whose nights drive the calendar + thumbnails (the
    # night camera for eclipticam).
    primary_cam = cam_sections[0][0]
    manifest_key = ('xoverpi/index.json' if camera == 'firstscope'
                    else f'{camera}/index.json')
    try:
        s3 = s3_client()
        paginator = s3.get_paginator('list_objects_v2')

        def list_all_nights():
            # Union of nights across all section cameras (v1 may publish
            # nights v3w didn't, and vice versa). This is the O(N) listing
            # the calendar used to do on every request; deferred so the
            # manifest fast path skips it entirely.
            night_set = set()
            for s3_cam, _label in cam_sections:
                for page_resp in paginator.paginate(
                        Bucket=ASTRO_BUCKET, Prefix=f'{s3_cam}/nights/',
                        Delimiter='/'):
                    for cp in page_resp.get('CommonPrefixes') or []:
                        night_set.add(cp['Prefix'].split('/')[-2])
            return sorted(night_set, reverse=True)

        nights = None  # populated lazily below (manifest path needs none)

        if is_calendar:
            # Fast path: a precomputed manifest at <camera>/index.json
            # (written nightly by astro's build-calendar-index) lets us
            # render the whole calendar from ONE S3 object: no per-night
            # list/get/presign, which used to make this page slower every
            # night. The manifest is keyed by the PUBLIC camera name and
            # already merges the v3w+v1 union for eclipticam. Falls back
            # to the per-night build below if it isn't published yet.
            manifest = None
            try:
                obj = s3.get_object(Bucket=ASTRO_BUCKET,
                                    Key=manifest_key)
                manifest = _json.loads(obj['Body'].read())
                # Nights that were not sky (astrocam indoors drying out,
                # 12-03..08) stay on S3 but leave the calendar and lists.
                manifest['nights'] = [e for e in manifest.get('nights', [])
                                      if not e.get('not_sky')]
            except Exception:
                manifest = None

            from routes.astro import astro_calendar_window, DARK_NIGHTS

            if want_index:
                # Links only: no thumbnails, so no presigning at all.
                # One S3 read and the page size is independent of how
                # many nights the camera has published.
                all_nights = (
                    sorted((e['night'] for e in manifest.get('nights', [])
                            if e.get('night')), reverse=True)
                    if manifest is not None else list_all_nights())
                _, _, weeks, months = astro_calendar_window(all_nights)
                from routes.astro import render_astro_nights_index
                return {
                    'statusCode': 200,
                    'body': render_astro_nights_index(
                        theme_css_js=THEME_CSS_JS, title=titles[camera],
                        camera=camera, weeks=weeks, months=months,
                        total_nights=len(all_nights),
                        n_dark=len(set(DARK_NIGHTS.get(camera, ()))
                                   & set(all_nights))),
                    'headers': {
                        'Content-Type': 'text/html; charset=utf-8'}}

            if manifest is not None:
                by_night = {e['night']: e
                            for e in manifest.get('nights', [])
                            if e.get('night')}
                nights = sorted(by_night, reverse=True)
                # Window FIRST, presign second: only the nights actually
                # rendered cost a presign, so the page no longer gets
                # slower with every night published.
                selected, window_label, weeks, months = \
                    astro_calendar_window(nights, week=want_week,
                                          month=want_month,
                                          show_all=want_all,
                                          dark=(DARK_NIGHTS.get(camera, ())
                                                if want_dark else None))
                nights_meta = []
                for n in selected:
                    entry = by_night[n]
                    tk = entry.get('thumb_key')
                    if tk and tk.startswith('eclipticam-v1/'):
                        tk = None  # the retired v1's picture, not this camera's
                    if tk and camera == 'eclipticam' and tk.endswith('/thumb.jpg'):
                        tk = tk[:-9] + 'max.jpg'
                    thumb_url = (get_presigned_url(tk, bucket=ASTRO_BUCKET)
                                 if tk else None)
                    nights_meta.append({
                        'night': n,
                        'thumb_url': thumb_url,
                        'summary': {
                            'n_frames': entry.get('n_frames'),
                            'n_stacked': entry.get('n_stacked'),
                            'stops': _rebase_stops(camera, entry.get('stops'),
                                                   entry),
                            'verdict': entry.get('verdict'),
                            # capture window for no-preview cards
                            'frames_utc': entry.get('frames_utc'),
                            # 30-min chunks darker than 16.5 mag/arcsec2:
                            # sizes the tile (idea 569, astro-storage's cull verdict)
                            'dark_chunks': entry.get('dark_chunks'),
                            'chunks': entry.get('chunks'),
                        }})

            if manifest is None:
                nights = list_all_nights()
                if not nights:
                    from routes.astro import render_astro_stub, render_eclipticam_subnav
                    subnav = (render_eclipticam_subnav("")
                              if camera.startswith("eclipticam") else None)
                    return {
                        'statusCode': 200,
                        'body': render_astro_stub(
                            theme_css_js=THEME_CSS_JS,
                            title=titles[camera],
                            subnav_html=subnav),
                        'headers': {
                            'Content-Type': 'text/html; charset=utf-8'}}
                # Slow fallback (pre-manifest): build calendar cards from
                # the primary (night) camera per night: thumbnail
                # (max.jpg, falling back to thumb.jpg) + summary.json for
                # the "X of Y frames stacked" line. Filenames are
                # un-prefixed post-split.
                selected, window_label, weeks, months = \
                    astro_calendar_window(nights, week=want_week,
                                          month=want_month,
                                          show_all=want_all,
                                          dark=(DARK_NIGHTS.get(camera, ())
                                                if want_dark else None))
                nights_meta = []
                for n in selected:
                    thumb_url = None
                    summary = None
                    listing_n = s3.list_objects_v2(
                        Bucket=ASTRO_BUCKET,
                        Prefix=f'{primary_cam}/nights/{n}/')
                    names_n = {it['Key'].split('/')[-1]: it['Key']
                               for it in listing_n.get('Contents', []) or []}
                    # Prefer the all-night max stack (more representative of
                    # the night, no clear/cloudy judgement needed).
                    # Fall back to thumb.jpg for legacy nights.
                    for thumb_key in ('max.jpg', 'thumb.jpg'):
                        if thumb_key in names_n:
                            thumb_url = get_presigned_url(
                                names_n[thumb_key], bucket=ASTRO_BUCKET)
                            break
                    if 'summary.json' in names_n:
                        try:
                            obj = s3.get_object(
                                Bucket=ASTRO_BUCKET,
                                Key=names_n['summary.json'])
                            summary = _json.loads(obj['Body'].read())
                            if summary:
                                anchor = summary.get('anchor') or {}
                                if 'stops' in anchor and anchor['stops'] is not None:
                                    summary['stops'] = _rebase_stops(camera, anchor['stops'],
                                                                     anchor)
                                elif 'per_s' in anchor:
                                    import math as _math
                                    per_s = anchor['per_s']
                                    pedestal = 2048.0 if camera == 'canon' else ASTRO_BLACK.get(camera, 50.0)
                                    exp_gain = 480.0 if camera == 'canon' else 59.9
                                    hours = summary.get('hours') or []
                                    min_hr = min((h.get('mean_brightness', 9999) for h in hours), default=None)
                                    if min_hr is not None:
                                        norm_min = min_hr / 64.0 if min_hr > 1000 else min_hr
                                        if per_s < 10:
                                            mean_adu = per_s * exp_gain
                                        elif per_s > 1000:
                                            mean_adu = per_s / 64.0
                                        else:
                                            if abs(per_s * exp_gain - norm_min) < abs(per_s - norm_min):
                                                mean_adu = per_s * exp_gain
                                            else:
                                                mean_adu = per_s
                                        summary['stops'] = round(_math.log2(max(mean_adu - pedestal, 0.5)), 2)
                        except Exception:
                            pass
                    nights_meta.append({'night': n, 'thumb_url': thumb_url,
                                        'summary': summary})
            # Multi-night combined brightness curve sits at the
            # primary camera's prefix root (un-prefixed filename),
            # refreshed daily by combined-brightness.
            # A week page charts its own seven nights (combined-brightness
            # --week); a month, all or dark page has no chart of its own,
            # and the latest week's would mislead there (Peter, 11-24).
            is_default_window = not (want_week or want_month or want_all
                                     or want_dark)
            combined_key = (f'{primary_cam}/weeks/{want_week}/brightness-combined.png'
                            if want_week else
                            f'{primary_cam}/brightness-combined.png')
            combined_url = None
            try:
                if not (is_default_window or want_week):
                    raise LookupError('no chart for this window')
                s3.head_object(Bucket=ASTRO_BUCKET, Key=combined_key)
                combined_url = get_presigned_url(
                    combined_key, bucket=ASTRO_BUCKET)
            except Exception:
                pass
            # Accumulated moon/sun nets: the reference-night max-stack with
            # Moon-net / sun-net display RETIRED 2026-07-06. The hand-marked
            # moon/sun nets were scaffolding to bootstrap v3w astrometry,
            # superseded by Altair-based star-ID (astro
            # design/retire-moon-marking-v1.md). The pipeline no longer
            # produces moon-net.png / sun-net.png. The astro template still
            # guards on these URLs, so None hides both blocks cleanly.
            moon_net_url = None
            sun_net_url = None
            from routes.astro import (render_astro_camera_calendar,
                                      render_firstscope_subnav,
                                      CAMERA_PHOTOS, CAMERA_VIEWS)
            if not is_default_window:
                CAMERA_VIEWS = {}
            view_urls = []
            for v in CAMERA_VIEWS.get(camera, []):
                try:
                    view_urls.append(get_presigned_url(
                        v['key'], bucket=ASTRO_BUCKET))
                except Exception:
                    view_urls.append(None)
            rig_url = None
            # The rig photo belongs on the camera's front page, not on
            # every past week or month (Peter, 11-24).
            if camera in CAMERA_PHOTOS and is_default_window:
                try:
                    rig_url = get_presigned_url(
                        CAMERA_PHOTOS[camera]['key'], bucket=ASTRO_BUCKET)
                except Exception:
                    pass
            return {
                'statusCode': 200,
                'body': render_astro_camera_calendar(
                    theme_css_js=THEME_CSS_JS, title=titles[camera],
                    camera=camera, nights_with_meta=nights_meta,
                    combined_brightness_url=combined_url,
                    moon_net_url=moon_net_url,
                    sun_net_url=sun_net_url,
                    window_label=window_label, weeks=weeks,
                    months=months, photo_url=rig_url,
                    view_urls=view_urls,
                    subnav_html=(render_firstscope_subnav('results')
                                 if camera == 'firstscope' else None)),
                'headers': {'Content-Type': 'text/html; charset=utf-8'}}

        # Nights nav strip (nights[:14]). Prefer the precomputed manifest
        # so a per-night page also skips the O(N) listing; fall back to
        # listing if no manifest is published yet.
        try:
            idx_obj = s3.get_object(Bucket=ASTRO_BUCKET,
                                    Key=manifest_key)
            manifest = _json.loads(idx_obj['Body'].read())
            nights = [e.get('night') for e in manifest.get('nights', [])]
        except Exception:
            nights = list_all_nights()

        # The rig's other cameras that saw this night, for the links across.
        same_night = []
        if camera.startswith('eclipticam'):
            for cam, label in (('eclipticam', 'Wide camera'),
                               ('eclipticam-hq16', 'Narrow camera'),
                               ('eclipticam-v1', 'v1 camera')):
                pfx = 'eclipticam-v3w' if cam == 'eclipticam' else cam
                if cam == camera or s3.list_objects_v2(
                        Bucket=ASTRO_BUCKET, Prefix=f'{pfx}/nights/{night}/',
                        MaxKeys=1).get('Contents'):
                    same_night.append((cam, label))

        # One section per camera prefix; each has its own listing with
        # un-prefixed filenames (post unify-cameras split).
        sections = []
        for s3_cam, label in cam_sections:
            listing = s3.list_objects_v2(
                Bucket=ASTRO_BUCKET,
                Prefix=f'{s3_cam}/nights/{night}/')
            names = {item['Key'].split('/')[-1]: item['Key']
                     for item in listing.get('Contents', []) or []}
            summary = None
            if 'summary.json' in names:
                obj = s3.get_object(Bucket=ASTRO_BUCKET,
                                    Key=names['summary.json'])
                summary = _json.loads(obj['Body'].read())
                if summary:
                    anchor = summary.get('anchor') or {}
                    if 'stops' in anchor and anchor['stops'] is not None:
                        summary['stops'] = _rebase_stops(
                            s3_cam if s3_cam in ASTRO_BLACK else
                            # the v1's stops have always been shown this way
                            ('eclipticam' if camera == 'eclipticam-v1' else camera),
                            anchor['stops'], anchor)
                    elif 'per_s' in anchor:
                        import math as _math
                        per_s = anchor['per_s']
                        pedestal = 2048.0 if camera == 'canon' else ASTRO_BLACK.get(camera, 50.0)
                        exp_gain = 480.0 if camera == 'canon' else 59.9
                        hours = summary.get('hours') or []
                        min_hr = min((h.get('mean_brightness', 9999) for h in hours), default=None)
                        if min_hr is not None:
                            norm_min = min_hr / 64.0 if min_hr > 1000 else min_hr
                            if per_s < 10:
                                mean_adu = per_s * exp_gain
                            elif per_s > 1000:
                                mean_adu = per_s / 64.0
                            else:
                                if abs(per_s * exp_gain - norm_min) < abs(per_s - norm_min):
                                    mean_adu = per_s * exp_gain
                                else:
                                    mean_adu = per_s
                            summary['stops'] = round(_math.log2(max(mean_adu - pedestal, 0.5)), 2)
            urls = {}
            for base in ('sweep-colour.mp4', 'sweep-mono.mp4',
                         'sweep-diff.mp4', 'sweep-detrans.mp4',
                         'sweep-detrans-deep.mp4',
                         'sweep-derot.mp4', 'sweep-derot-deep.mp4', 'sweep-glow.mp4',
                         # -web variants are what the page actually plays
                         # (1280-wide, +faststart, ~5MB vs 130-180MB).
                         # They must be presigned here or the route's
                         # lookup silently falls back to full-res.
                         'sweep-colour-web.mp4', 'sweep-mono-web.mp4',
                         'sweep-diff-web.mp4', 'sweep-detrans-web.mp4',
                         'sweep-detrans-deep-web.mp4',
                         'sweep-derot-web.mp4', 'sweep-derot-deep-web.mp4', 'sweep-glow-web.mp4',
                         'poster-colour.jpg', 'poster-mono.jpg',
                         'poster-diff.jpg', 'poster-detrans.jpg',
                         'poster-detrans-deep.jpg',
                         'poster-derot.jpg', 'poster-derot-deep.jpg', 'poster-glow.jpg',
                         'night-still.jpg', 'night-still-annotated.jpg',
                         'night-still-annotated-dark.jpg',
                         'star-counts.png', 'star-colours.png',
                         'star-crops.jpg',
                         'sky-labelled.jpg', 'hq16-in-v3w.jpg',
                         'fan-labelled.jpg', 'fan-labelled-web.jpg',
                         'derot.jpg', 'max.jpg', 'brightness.png',
                         'thumb.jpg'):
                if base in names:
                    urls[base] = get_presigned_url(
                        names[base], bucket=ASTRO_BUCKET)
            if summary or urls:
                sections.append({'label': label,
                                 'anchor': s3_cam.split('-', 1)[1] if '-' in s3_cam else None,
                                 'summary': summary, 'urls': urls,
                                 'stamp_camera': s3_cam,
                                 'stamp_night': night})
                if camera == 'firstscope':
                    # What the still's swipe needs: up to a month either way.
                    # A presign is local, so this costs no S3 call; a night
                    # with no still 404s and the page's script skips it.
                    order = sorted(n for n in nights if n)
                    if night not in order:
                        order = sorted(order + [night])
                    i = order.index(night)
                    sections[-1]['still_base'] = f'/astro/{camera}/night/'
                    sections[-1]['still_nights'] = [
                        (n, get_presigned_url(
                            f'{s3_cam}/nights/{n}/night-still-annotated-dark.jpg',
                            bucket=ASTRO_BUCKET))
                        for n in order[max(0, i - 30):i + 31]]
                    # Last in the set, from bin/night-still-composite.
                    sections[-1]['still_composite'] = get_presigned_url(
                        f'{s3_cam}/night-still-composite.jpg',
                        bucket=ASTRO_BUCKET)
    except Exception as e:
        return {'statusCode': 500,
                'body': f'<p>error: {e}</p>',
                'headers': {'Content-Type': 'text/html'}}
    from routes.astro import render_astro_camera_page
    return {
        'statusCode': 200,
        'body': render_astro_camera_page(
            theme_css_js=THEME_CSS_JS, title=titles[camera],
            camera=camera, night=night, sections=sections,
            nights=nights, is_dashboard=False, same_night=same_night),
        'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_eclipticam_subpage(rq):
    """Subpages under /astro/eclipticam:
    - /astro/eclipticam/v3w (wide view)
    - /astro/eclipticam/hq16 (narrow view)
    - /astro/eclipticam/history (history of the cameras)
    """
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    import json as _json
    m = re.search(r'/astro/eclipticam/(v3w|hq16|history)/?$', path)
    if not m:
        return {'statusCode': 404, 'body': 'Not Found',
                'headers': {'Content-Type': 'text/plain'}}
    subpage = m.group(1)

    from routes.astro import (render_eclipticam_v3w_page,
                              render_eclipticam_hq16_page,
                              render_eclipticam_history_page,
                              astro_calendar_window)

    s3 = s3_client()

    if subpage == 'v3w':
        comparison_url = None
        try:
            comparison_url = get_presigned_url(
                'site/eclipticam-v3w-hq16.jpg', bucket=ASTRO_BUCKET)
        except Exception:
            pass

        combined_url = None
        try:
            # same chart the calendar shows, refreshed daily by combined-brightness
            s3.head_object(Bucket=ASTRO_BUCKET,
                           Key='eclipticam-v3w/brightness-combined.png')
            combined_url = get_presigned_url(
                'eclipticam-v3w/brightness-combined.png', bucket=ASTRO_BUCKET)
        except Exception:
            pass

        nights_meta = []
        window_label, weeks, months = '', (), ()
        try:
            manifest_obj = s3.get_object(
                Bucket=ASTRO_BUCKET, Key='eclipticam/index.json')
            manifest = _json.loads(
                manifest_obj['Body'].read().decode('utf-8'))
            all_nights = manifest.get('nights', [])
            night_names = [e.get('night') for e in all_nights if e.get('night')]
            selected, window_label, weeks, months = astro_calendar_window(
                night_names, show_all=False)
            by_night = {e.get('night'): e for e in all_nights}
            for n in selected:
                entry = by_night.get(n) or {}
                thumb_url = None
                tk = entry.get('thumb_key')
                # The joint manifest fell back to the v1's picture on a few
                # nights; that is not this camera's.
                if tk and not tk.startswith('eclipticam-v1/'):
                    try:
                        thumb_url = get_presigned_url(tk, bucket=ASTRO_BUCKET)
                    except Exception:
                        pass
                nights_meta.append({
                    'night': n,
                    'thumb_url': thumb_url,
                    'summary': {
                        'n_frames': entry.get('n_frames'),
                        'n_stacked': entry.get('n_stacked'),
                        'stops': _rebase_stops('eclipticam', entry.get('stops'), entry),
                        'verdict': entry.get('verdict'),
                        'frames_utc': entry.get('frames_utc'),
                    }
                })
        except Exception as e:
            print(f"eclipticam/v3w: error loading manifest: {e}")

        html = render_eclipticam_v3w_page(
            theme_css_js=THEME_CSS_JS,
            title='Ecliptic Camera, wide · Peter Grecian',
            nights_with_meta=nights_meta,
            comparison_url=comparison_url,
            combined_brightness_url=combined_url,
            window_label=window_label,
            weeks=weeks,
            months=months)
        return {'statusCode': 200,
                'body': html,
                'headers': {'Content-Type': 'text/html; charset=utf-8'}}

    elif subpage == 'hq16':
        first_light_url = None
        try:
            first_light_url = get_presigned_url(
                'site/eclipticam-v3w-hq16.jpg', bucket=ASTRO_BUCKET)
        except Exception:
            pass

        window_label, weeks, months = '', (), ()
        nights_meta = []
        try:
            manifest_obj = s3.get_object(
                Bucket=ASTRO_BUCKET, Key='eclipticam-hq16/index.json')
            manifest = _json.loads(
                manifest_obj['Body'].read().decode('utf-8'))
            by_night = {e['night']: e for e in manifest.get('nights', [])
                        if e.get('night')}
            selected, window_label, weeks, months = astro_calendar_window(
                sorted(by_night, reverse=True), show_all=False)
            for n in selected:
                entry = by_night[n]
                thumb_url = None
                if entry.get('thumb_key'):
                    try:
                        thumb_url = get_presigned_url(
                            entry['thumb_key'], bucket=ASTRO_BUCKET)
                    except Exception:
                        pass
                nights_meta.append({
                    'night': entry['night'],
                    'thumb_url': thumb_url,
                    'summary': {
                        'n_frames': entry.get('n_frames'),
                        'n_stacked': entry.get('n_stacked'),
                        'stops': _rebase_stops('eclipticam-hq16', entry.get('stops'), entry),
                        'verdict': entry.get('verdict'),
                        'frames_utc': entry.get('frames_utc'),
                    }
                })
            nights_meta.sort(key=lambda n: n['night'], reverse=True)
        except Exception as e:
            print(f"eclipticam/hq16: error loading manifest: {e}")

        html = render_eclipticam_hq16_page(
            theme_css_js=THEME_CSS_JS,
            title='Ecliptic Camera, narrow · Peter Grecian',
            first_light_url=first_light_url,
            nights_with_meta=nights_meta,
            window_label=window_label,
            weeks=weeks,
            months=months)
        return {'statusCode': 200,
                'body': html,
                'headers': {'Content-Type': 'text/html; charset=utf-8'}}

    elif subpage == 'history':
        rig_new_url = None
        rig_old_url = None
        try:
            rig_new_url = get_presigned_url(
                'site/eclipticam-rig-20261014.jpg', bucket=ASTRO_BUCKET)
        except Exception:
            pass
        try:
            rig_old_url = get_presigned_url(
                'site/eclipticam-rig.jpg', bucket=ASTRO_BUCKET)
        except Exception:
            pass

        html = render_eclipticam_history_page(
            theme_css_js=THEME_CSS_JS,
            title='Ecliptic Camera: History of the Cameras · Peter Grecian',
            rig_new_url=rig_new_url,
            rig_old_url=rig_old_url)
        return {'statusCode': 200,
                'body': html,
                'headers': {'Content-Type': 'text/html; charset=utf-8'}}

    return {'statusCode': 404, 'body': 'Not Found',
            'headers': {'Content-Type': 'text/plain'}}


def _route_starcam(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    is_dashboard = not path.endswith('/all')
    import json as _json
    try:
        s3 = s3_client()
        paginator = s3.get_paginator('list_objects_v2')
        nights = []
        for page_resp in paginator.paginate(
                Bucket=STARCAM_BUCKET, Prefix='nights/',
                Delimiter='/'):
            for cp in page_resp.get('CommonPrefixes') or []:
                night_str = cp['Prefix'].split('/')[-2]
                try:
                    obj = s3.get_object(
                        Bucket=STARCAM_BUCKET,
                        Key=f'nights/{night_str}/summary.json')
                    s = _json.loads(obj['Body'].read())
                    agg = s.get('aggregate', {}) or {}
                    nights.append({
                        'night': night_str,
                        'verdict': s.get('verdict', 'no-data'),
                        'hours_ok': agg.get('hours_ok', 0),
                        'hours_total': agg.get('hours_total', 0),
                        'pole_spread_px': agg.get('pole_spread_px'),
                    })
                except Exception:
                    continue
        nights.sort(key=lambda n: n['night'], reverse=True)
        hero_url = None
        hero_night = None
        if is_dashboard:
            # Hero plot lives at the bucket root (not under a date).
            hero_url = get_presigned_url(
                'nights/brightness.png', bucket=STARCAM_BUCKET)
            hero_night = nights[0]['night'] if nights else None
    except Exception as e:
        return {'statusCode': 500,
                'body': f'<p>error: {e}</p>',
                'headers': {'Content-Type': 'text/html'}}
    from routes.camera import render_starcam_nights_index
    kwargs = {}
    if is_dashboard:
        kwargs = {'weeks_limit': 3, 'hero_url': hero_url,
                  'hero_night': hero_night}
    return {'statusCode': 200,
            'body': render_starcam_nights_index(nights, **kwargs),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_starcam_night(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    import json as _json
    import re as _re
    night_str = path.rstrip('/').rsplit('/', 1)[-1]
    if not _re.fullmatch(r'\d{4}-\d{2}-\d{2}', night_str):
        return {'statusCode': 400,
                'body': '<p>invalid night</p>',
                'headers': {'Content-Type': 'text/html'}}
    key_prefix = f'nights/{night_str}/'
    try:
        s3 = s3_client()
        obj = s3.get_object(Bucket=STARCAM_BUCKET,
                            Key=f'{key_prefix}summary.json')
        summary = _json.loads(obj['Body'].read())
        # List the night's objects to pick up sum_*.jpg etc.
        listing = s3.list_objects_v2(Bucket=STARCAM_BUCKET,
                                     Prefix=key_prefix)
        urls = {}
        for item in listing.get('Contents', []) or []:
            name = item['Key'].split('/')[-1]
            urls[name] = get_presigned_url(
                item['Key'], bucket=STARCAM_BUCKET)
    except s3.exceptions.NoSuchKey:
        return {'statusCode': 404,
                'body': f'<p>no data for {night_str}</p>',
                'headers': {'Content-Type': 'text/html'}}
    except Exception as e:
        return {'statusCode': 500,
                'body': f'<p>error: {e}</p>',
                'headers': {'Content-Type': 'text/html'}}
    from routes.camera import render_starcam_night_results
    return {'statusCode': 200,
            'body': render_starcam_night_results(night_str, summary, urls),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_starcam_gallery(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    day_param = query_params.get('day', '')
    week_param = query_params.get('week', '')
    month_param = query_params.get('month', '')
    year_param = query_params.get('year', '')
    page_param = int(query_params.get('page', '1'))
    per_page = 20

    if year_param:
        months = _months_in_year(year_param, STARCAM_EARLIEST_DATE)
        # One listing for the whole year; this used to be one
        # S3 round trip per day and timed the Lambda out (503).
        counts = count_images_by_date('starcam', year_param)
        months_with_counts = []
        for m in reversed(months):
            days = _days_in_month(m, STARCAM_EARLIEST_DATE)
            count = sum(counts.get(d, 0) for d in days)
            if count > 0:
                months_with_counts.append((m, count))
        from routes.camera import render_gallery_year
        html += render_gallery_year('Star Camera', year_param, months_with_counts,
                                    gallery_path='gallery', latest_path='../starcam')

    elif month_param:
        weeks = _weeks_in_month(month_param, STARCAM_EARLIEST_DATE)
        counts = count_images_by_date('starcam', month_param)
        weeks_with_days = []
        for w in reversed(weeks):
            w_days = _days_in_week(w, STARCAM_EARLIEST_DATE)
            w_days = [d for d in w_days if d[:7] == month_param]
            day_counts = []
            for d in reversed(w_days):
                count = counts.get(d, 0)
                if count > 0:
                    day_counts.append((d, count))
            if day_counts:
                weeks_with_days.append((w, day_counts))
        from routes.camera import render_gallery_month
        html += render_gallery_month('Star Camera', month_param, weeks_with_days,
                                      gallery_path='gallery', latest_path='../starcam',
                                      year_str=month_param[:4])

    elif week_param:
        w_days = _days_in_week(week_param, STARCAM_EARLIEST_DATE)
        # A week can straddle a month boundary: one listing each.
        counts = {}
        for _period in sorted({d[:7] for d in w_days}):
            counts.update(count_images_by_date('starcam', _period))
        days_with_counts = []
        for d in reversed(w_days):
            count = counts.get(d, 0)
            if count > 0:
                days_with_counts.append((d, count))
        from datetime import date as _date
        iso_year, iso_week = int(week_param[:4]), int(week_param.split('W')[1])
        thursday = _date.fromisocalendar(iso_year, iso_week, 4)
        month_str = thursday.strftime('%Y-%m')
        from routes.camera import render_gallery_week
        html += render_gallery_week('Star Camera', week_param, days_with_counts,
                                     gallery_path='gallery', latest_path='../starcam',
                                     month_str=month_str)

    else:
        if not day_param:
            day_param = _today_london()
        all_day_images = get_starcam_images_for_date(day_param)
        total = len(all_day_images)
        total_pages = max(1, math.ceil(total / per_page))
        page_param = max(1, min(page_param, total_pages))
        page_images = all_day_images[(page_param - 1) * per_page : page_param * per_page]
        week_iso = _iso_week_for_date(day_param)
        from routes.camera import render_gallery_day
        html += render_gallery_day(
            'Star Camera', day_param, page_images,
            page=page_param, total_pages=total_pages, total_images=total,
            thumb_key_fn=starcam_thumb_key,
            gallery_path='gallery', latest_path='../starcam', fullres_path='../starcam/fullres',
            week_iso=week_iso,
        )
    return html


def _route_starcam_timelapse(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_timelapse_index
    _init_theme(THEME_CSS_JS)
    qs = event.get('queryStringParameters') or {}
    focus = qs.get('date')
    return {'statusCode': 200,
            'body': render_timelapse_index(focus_date=focus, camera='starcam'),
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_starcam_timelapse_day(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import render_timelapse_day_fragment
    qs = event.get('queryStringParameters') or {}
    date = (qs.get('date') or '').strip()
    frag = render_timelapse_day_fragment(date, camera='starcam') if date else None
    if frag is None:
        return {'statusCode': 400, 'body': '<p>invalid date</p>',
                'headers': {'Content-Type': 'text/html'}}
    return {'statusCode': 200, 'body': frag,
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_starcam_player(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    from routes.gardencam import _init_theme, render_skycam_player
    _init_theme(THEME_CSS_JS)
    qs = event.get('queryStringParameters') or {}
    mvqs = event.get('multiValueQueryStringParameters') or {}
    key = qs.get('key', '')
    src = qs.get('src')
    srcs = mvqs.get('src') if mvqs and len(mvqs.get('src') or []) > 1 else None
    def _f(name):
        v = qs.get(name)
        if v in (None, ''): return None
        try: return float(v)
        except (TypeError, ValueError): return None
    clip_param = qs.get('clip') or ''
    clips_arg = []
    for piece in clip_param.split(','):
        piece = piece.strip()
        if not piece or '-' not in piece:
            continue
        a, _, b = piece.partition('-')
        try:
            clips_arg.append((float(a), float(b)))
        except ValueError:
            continue
    page = render_skycam_player(key, in_sec=_f('in'), out_sec=_f('out'),
                                src=src, srcs=srcs,
                                clips=clips_arg or None)
    if page is None:
        return {'statusCode': 400, 'body': '<h1>400</h1><p>Invalid key.</p>',
                'headers': {'Content-Type': 'text/html'}}
    return {'statusCode': 200, 'body': page,
            'headers': {'Content-Type': 'text/html; charset=utf-8'}}


def _route_starcam_videos(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    s3 = s3_client()
    videos = []
    try:
        paginator = s3.get_paginator('list_objects_v2')
        for page in paginator.paginate(Bucket=STARCAM_BUCKET, Prefix='videos/'):
            for obj in page.get('Contents', []):
                key = obj['Key']
                if not key.endswith('.mp4'):
                    continue
                basename = key.rsplit('/', 1)[-1].replace('.mp4', '')
                videos.append({
                    'key': key,
                    'url': f"play?key={key}",
                    'size_mb': obj['Size'] / 1048576,
                    'label': basename,
                    'is_daily': False,
                })
    except Exception as e:
        print(f"Error listing starcam videos: {e}")

    from routes.camera import render_videos_day
    html += render_videos_day('Star Camera', _today_london(), videos,
                               latest_path='../starcam', gallery_path='gallery',
                               videos_path='videos', week_iso=_iso_week_for_date(_today_london()))
    return html


def _route_starcam_play(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    video_key = query_params.get('key', '')
    s3 = s3_client()

    try:
        s3.head_object(Bucket=STARCAM_BUCKET, Key=video_key)
        video_url = s3.generate_presigned_url(
            'get_object', Params={'Bucket': STARCAM_BUCKET, 'Key': video_key},
            ExpiresIn=stable_expires(7200))
        basename = video_key.rsplit('/', 1)[-1].replace('.mp4', '')
        from routes.camera import render_skycam_player
        html += render_skycam_player(video_url, basename, hours=[])
    except Exception as e:
        print(f"Error loading starcam video: {e}")
        html += '<p style="color:#888; text-align:center; margin-top:3rem;">Video not found.</p>'
    return html


def _route_starcam_fullres(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    params = event.get('queryStringParameters') or {}
    image_key = params.get('key', '')
    if image_key:
        image_url = get_presigned_url(image_key, bucket=STARCAM_BUCKET)
        ts = parse_timestamp_from_key(image_key) or image_key
        from routes.camera import render_camera_fullres
        html += render_camera_fullres('Star Camera', image_url, ts,
                                      latest_path='../starcam', gallery_path='gallery')
    else:
        html += '<p>No image specified.</p>'
    return html


def _route_skycam_gallery(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    day_param = query_params.get('day', '')
    week_param = query_params.get('week', '')
    month_param = query_params.get('month', '')
    year_param = query_params.get('year', '')
    page_param = int(query_params.get('page', '1'))
    per_page = 20

    if year_param:
        months = _months_in_year(year_param, SKYCAM_EARLIEST_DATE)
        # One listing for the whole year; this used to be one
        # S3 round trip per day and timed the Lambda out (503).
        counts = count_images_by_date('skycam', year_param)
        months_with_counts = []
        for m in reversed(months):
            days = _days_in_month(m, SKYCAM_EARLIEST_DATE)
            count = sum(counts.get(d, 0) for d in days)
            if count > 0:
                months_with_counts.append((m, count))
        from routes.camera import render_gallery_year
        html += render_gallery_year('Sky Camera', year_param, months_with_counts,
                                    gallery_path='gallery', latest_path='../skycam',
                                    videos_path='videos')

    elif month_param:
        weeks = _weeks_in_month(month_param, SKYCAM_EARLIEST_DATE)
        counts = count_images_by_date('skycam', month_param)
        weeks_with_days = []
        for w in reversed(weeks):
            w_days = _days_in_week(w, SKYCAM_EARLIEST_DATE)
            w_days = [d for d in w_days if d[:7] == month_param]
            day_counts = []
            for d in reversed(w_days):
                count = counts.get(d, 0)
                if count > 0:
                    day_counts.append((d, count))
            if day_counts:
                weeks_with_days.append((w, day_counts))
        from routes.camera import render_gallery_month
        html += render_gallery_month('Sky Camera', month_param, weeks_with_days,
                                      gallery_path='gallery', latest_path='../skycam',
                                      year_str=month_param[:4], videos_path='videos')

    elif week_param:
        w_days = _days_in_week(week_param, SKYCAM_EARLIEST_DATE)
        # A week can straddle a month boundary: one listing each.
        counts = {}
        for _period in sorted({d[:7] for d in w_days}):
            counts.update(count_images_by_date('skycam', _period))
        days_with_counts = []
        for d in reversed(w_days):
            count = counts.get(d, 0)
            if count > 0:
                days_with_counts.append((d, count))
        from datetime import date as _date
        iso_year, iso_week = int(week_param[:4]), int(week_param.split('W')[1])
        thursday = _date.fromisocalendar(iso_year, iso_week, 4)
        month_str = thursday.strftime('%Y-%m')
        from routes.camera import render_gallery_week
        html += render_gallery_week('Sky Camera', week_param, days_with_counts,
                                     gallery_path='gallery', latest_path='../skycam',
                                     month_str=month_str, videos_path='videos')

    else:
        if not day_param:
            day_param = _today_london()
        all_day_images = get_skycam_images_for_date(day_param)
        total = len(all_day_images)
        total_pages = max(1, math.ceil(total / per_page))
        page_param = max(1, min(page_param, total_pages))
        page_images = all_day_images[(page_param - 1) * per_page : page_param * per_page]
        week_iso = _iso_week_for_date(day_param)
        skycam_stats = get_skycam_stats_for_date(day_param, thin_minutes=10)
        from routes.camera import render_gallery_day
        html += render_gallery_day(
            'Sky Camera', day_param, page_images,
            page=page_param, total_pages=total_pages, total_images=total,
            thumb_key_fn=skycam_thumb_key,
            gallery_path='gallery', latest_path='../skycam', fullres_path='../skycam/fullres',
            week_iso=week_iso, videos_path='videos',
            exposure_data=skycam_stats,
        )
    return html


def _route_skycam_fullres(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    params = event.get('queryStringParameters') or {}
    image_key = params.get('key', '')
    if image_key:
        image_url = get_presigned_url(image_key)
        ts = parse_timestamp_from_key(image_key) or image_key
        from routes.camera import render_camera_fullres
        html += render_camera_fullres('Sky Camera', image_url, ts,
                                      latest_path='../skycam', gallery_path='gallery')
    else:
        html += '<p>No image specified.</p>'
    return html


def _route_skycam_videos(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}

    s3 = s3_client()

    def _presign_vid(key):
        return s3.generate_presigned_url(
            'get_object', Params={'Bucket': GARDENCAM_BUCKET, 'Key': key}, ExpiresIn=stable_expires(3600))

    def _list_videos_for_prefix(prefix):
        """List mp4 videos under an S3 prefix, return sorted newest-first."""
        vids = []
        try:
            paginator = s3.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
                for obj in page.get('Contents', []):
                    key = obj['Key']
                    if not key.endswith('.mp4'):
                        continue
                    basename = key.rsplit('/', 1)[-1].replace('.mp4', '')
                    ts_part = basename.replace('sky_', '')
                    is_daily = ts_part.endswith('_daily')
                    is_combined = ts_part.endswith('_combined')
                    is_night = ts_part.endswith('_night')
                    is_special = is_daily or is_combined or is_night
                    if is_daily:
                        date_part = ts_part.replace('_daily', '')
                        try:
                            dt = datetime.strptime(date_part, '%Y%m%d')
                        except ValueError:
                            dt = obj['LastModified'].replace(tzinfo=None)
                        label = 'Full Day'
                    elif is_combined:
                        date_part = ts_part.replace('_combined', '')
                        try:
                            dt = datetime.strptime(date_part, '%Y%m%d')
                        except ValueError:
                            dt = obj['LastModified'].replace(tzinfo=None)
                        label = 'Full Day (sky + garden)'
                    elif is_night:
                        date_part = ts_part.replace('_night', '')
                        try:
                            dt = datetime.strptime(date_part, '%Y%m%d')
                        except ValueError:
                            dt = obj['LastModified'].replace(tzinfo=None)
                        label = 'Night Sky'
                    else:
                        try:
                            dt = datetime.strptime(ts_part, '%Y%m%d_%H')
                            label = dt.strftime('%H:00')
                        except ValueError:
                            label = ts_part
                            dt = obj['LastModified'].replace(tzinfo=None)
                    vids.append({
                        'key': key,
                        'url': f"play?key={key}",
                        'size_mb': obj['Size'] / 1048576,
                        'label': label, 'dt': dt,
                        'is_daily': is_special,
                    })
        except Exception as e:
            print(f"Error listing skycam videos ({prefix}): {e}")
        vids.sort(key=lambda v: (not v.get('is_daily'), v['dt']), reverse=True)
        return vids

    def _count_videos_for_day(day_str):
        """Count videos for a specific day via S3 prefix."""
        try:
            day_dt = datetime.strptime(day_str, '%Y-%m-%d')
        except ValueError:
            return 0
        prefix = f"skycam/videos/{day_dt.strftime('%Y/%m/%d')}/"
        count = 0
        try:
            paginator = s3.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
                count += sum(1 for obj in page.get('Contents', []) if obj['Key'].endswith('.mp4'))
        except Exception:
            pass
        return count

    def _count_videos_for_month(month_str):
        """Count videos for a month."""
        try:
            month_dt = datetime.strptime(month_str + '-01', '%Y-%m-%d')
        except ValueError:
            return 0
        prefix = f"skycam/videos/{month_dt.strftime('%Y/%m')}/"
        count = 0
        try:
            paginator = s3.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
                count += sum(1 for obj in page.get('Contents', []) if obj['Key'].endswith('.mp4'))
        except Exception:
            pass
        return count

    def _days_with_videos_in_month(month_str):
        """Return list of (day_str, count) for days with videos, newest first."""
        try:
            month_dt = datetime.strptime(month_str + '-01', '%Y-%m-%d')
        except ValueError:
            return []
        prefix = f"skycam/videos/{month_dt.strftime('%Y/%m')}/"
        days_seen = {}
        try:
            paginator = s3.get_paginator('list_objects_v2')
            for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
                for obj in page.get('Contents', []):
                    key = obj['Key']
                    if not key.endswith('.mp4'):
                        continue
                    parts = key.split('/')
                    if len(parts) >= 5:
                        day_str = f"{parts[2]}-{parts[3]}-{parts[4]}"
                        days_seen[day_str] = days_seen.get(day_str, 0) + 1
        except Exception as e:
            print(f"Error listing skycam videos for month {month_str}: {e}")
        return sorted(days_seen.items(), reverse=True)

    day_param = query_params.get('day', '')
    week_param = query_params.get('week', '')
    month_param = query_params.get('month', '')
    year_param = query_params.get('year', '')
    # Video earliest date matches skycam images
    VIDEO_EARLIEST = SKYCAM_EARLIEST_DATE

    if year_param:
        months = _months_in_year(year_param, VIDEO_EARLIEST)
        months_with_counts = []
        for m in reversed(months):
            count = _count_videos_for_month(m)
            if count > 0:
                months_with_counts.append((m, count))
        from routes.camera import render_videos_year
        html += render_videos_year('Sky Camera', year_param, months_with_counts,
                                   latest_path='../skycam', gallery_path='gallery', videos_path='videos')

    elif month_param:
        days_list = _days_with_videos_in_month(month_param)
        from routes.camera import render_videos_month
        html += render_videos_month('Sky Camera', month_param, days_list,
                                     latest_path='../skycam', gallery_path='gallery',
                                     videos_path='videos', year_str=month_param[:4])

    elif week_param:
        w_days = _days_in_week(week_param, VIDEO_EARLIEST)
        days_with_counts = []
        for d in reversed(w_days):
            count = _count_videos_for_day(d)
            if count > 0:
                days_with_counts.append((d, count))
        from datetime import date as _date
        iso_year, iso_week = int(week_param[:4]), int(week_param.split('W')[1])
        thursday = _date.fromisocalendar(iso_year, iso_week, 4)
        month_str = thursday.strftime('%Y-%m')
        from routes.camera import render_videos_week
        html += render_videos_week('Sky Camera', week_param, days_with_counts,
                                    latest_path='../skycam', gallery_path='gallery',
                                    videos_path='videos', month_str=month_str)

    else:
        # Day view (default: today, falling back to most recent day with videos)
        if not day_param:
            day_param = _today_london()
            try:
                day_dt = datetime.strptime(day_param, '%Y-%m-%d')
            except ValueError:
                day_dt = datetime.utcnow()
                day_param = day_dt.strftime('%Y-%m-%d')
            prefix = f"skycam/videos/{day_dt.strftime('%Y/%m/%d')}/"
            videos = _list_videos_for_prefix(prefix)
            # If today is empty, find the most recent day with videos using
            # delimiter-based S3 listing (3 requests: year→month→day) rather
            # than scanning backwards one day at a time (up to 30 requests).
            if not videos:
                def _most_recent_prefix(prefix):
                    """Return the lexicographically last common prefix under prefix/."""
                    resp = s3.list_objects_v2(
                        Bucket=GARDENCAM_BUCKET, Prefix=prefix, Delimiter='/')
                    prefixes = [p['Prefix'] for p in resp.get('CommonPrefixes', [])]
                    return prefixes[-1] if prefixes else None
                year_pfx  = _most_recent_prefix('skycam/videos/')
                month_pfx = _most_recent_prefix(year_pfx)  if year_pfx  else None
                day_pfx   = _most_recent_prefix(month_pfx) if month_pfx else None
                if day_pfx:
                    videos = _list_videos_for_prefix(day_pfx)
                    # Parse YYYY/MM/DD from the prefix
                    parts = day_pfx.rstrip('/').split('/')
                    if len(parts) >= 3:
                        day_param = f"{parts[-3]}-{parts[-2]}-{parts[-1]}"
        else:
            try:
                day_dt = datetime.strptime(day_param, '%Y-%m-%d')
            except ValueError:
                day_dt = datetime.utcnow()
                day_param = day_dt.strftime('%Y-%m-%d')
            prefix = f"skycam/videos/{day_dt.strftime('%Y/%m/%d')}/"
            videos = _list_videos_for_prefix(prefix)
        week_iso = _iso_week_for_date(day_param)
        try:
            skycam_stats = get_skycam_stats_for_date(day_param, thin_minutes=10)
        except Exception as e:
            print(f"skycam stats unavailable: {e}")
            skycam_stats = []
        from routes.camera import render_videos_day
        html += render_videos_day('Sky Camera', day_param, videos,
                                   latest_path='../skycam', gallery_path='gallery',
                                   videos_path='videos', week_iso=week_iso,
                                   exposure_data=skycam_stats)
    return html


def _route_skycam_starcam(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    s3 = s3_client()
    from collections import defaultdict
    nights = defaultdict(int)  # evening_date -> count

    paginator = s3.get_paginator('list_objects_v2')
    for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix='skycam/stacked/'):
        for obj in page.get('Contents', []):
            key = obj['Key']
            # Extract timestamp from filename: sky_YYYYMMDD_HHMMSS_stacked.jpg
            fname = key.rsplit('/', 1)[-1]
            if not fname.endswith('_stacked.jpg'):
                continue
            ts_part = fname.replace('sky_', '').replace('_stacked.jpg', '')
            try:
                ts = datetime.strptime(ts_part, '%Y%m%d_%H%M%S')
                # Heuristic: UTC hour < 12 = belongs to previous evening
                if ts.hour < 12:
                    evening = (ts - timedelta(days=1)).strftime('%Y-%m-%d')
                else:
                    evening = ts.strftime('%Y-%m-%d')
                nights[evening] += 1
            except ValueError:
                pass

    sorted_nights = sorted(nights.items(), reverse=True)
    from routes.camera import render_starcam_index
    html += render_starcam_index(sorted_nights)
    return html


def _route_skycam_starcam_night(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    evening_date = query_params.get('date', '')
    if not evening_date:
        html += '<p style="color:#888; text-align:center;">No date specified.</p>'
    else:
        s3 = s3_client()
        from zoneinfo import ZoneInfo
        ev_dt = datetime.strptime(evening_date, '%Y-%m-%d')
        morning_dt = ev_dt + timedelta(days=1)

        # Search evening date (hours >= 12 UTC) and morning date (hours < 12 UTC)
        stacked = []
        for search_date, hour_filter in [(ev_dt, lambda h: h >= 12), (morning_dt, lambda h: h < 12)]:
            prefix = f"skycam/{search_date.strftime('%Y/%m/%d')}/"
            try:
                paginator = s3.get_paginator('list_objects_v2')
                for page in paginator.paginate(Bucket=GARDENCAM_BUCKET, Prefix=prefix):
                    for obj in page.get('Contents', []):
                        key = obj['Key']
                        if '_stacked.jpg' not in key:
                            continue
                        fname = key.rsplit('/', 1)[-1]
                        ts_part = fname.replace('sky_', '').replace('_stacked.jpg', '')
                        try:
                            ts = datetime.strptime(ts_part, '%Y%m%d_%H%M%S')
                            if hour_filter(ts.hour):
                                local_ts = ts.replace(tzinfo=timezone.utc).astimezone(ZoneInfo("Europe/London"))
                                url = s3.generate_presigned_url(
                                    'get_object', Params={'Bucket': GARDENCAM_BUCKET, 'Key': key},
                                    ExpiresIn=stable_expires(7200))
                                # Read S3 metadata for stats
                                meta = {}
                                try:
                                    head = s3.head_object(Bucket=GARDENCAM_BUCKET, Key=key)
                                    meta = head.get('Metadata', {})
                                except Exception:
                                    pass
                                local_h = local_ts.hour + local_ts.minute / 60
                                delta = local_h if local_h < 12 else local_h - 24
                                stacked.append({
                                    'url': url,
                                    'key': key,
                                    'timestamp': local_ts.strftime('%H:%M BST'),
                                    'sort_key': ts.isoformat(),
                                    'stack_count': meta.get('stack-count', ''),
                                    'darkest_100_avg': meta.get('darkest-100-avg', ''),
                                    'delta': round(delta, 2),
                                })
                        except ValueError:
                            pass
            except Exception:
                pass

        stacked.sort(key=lambda x: x.get('sort_key', x['timestamp']))

        # Query DynamoDB for hourly brightness through the night
        # Filenames are predictable: sky_YYYYMMDD_HH0000.jpg
        brightness_data = []
        try:
            from zoneinfo import ZoneInfo
            dynamodb = boto3.resource('dynamodb', region_name=GARDENCAM_REGION)
            stats_table = dynamodb.Table('gardencam-stats')
            # Evening hours (18-23 UTC on evening date) + morning hours (00-11 UTC on morning date)
            hours = [(ev_dt, h) for h in range(18, 24)] + [(morning_dt, h) for h in range(0, 12)]
            for dt, h in hours:
                filename = f"sky_{dt.strftime('%Y%m%d')}_{h:02d}0000.jpg"
                try:
                    resp = stats_table.get_item(Key={'filename': filename})
                    item = resp.get('Item')
                    if item:
                        avg_b = float(item.get('avg_brightness', 0))
                        utc_ts = datetime(dt.year, dt.month, dt.day, h, tzinfo=timezone.utc)
                        local_ts = utc_ts.astimezone(ZoneInfo("Europe/London"))
                        local_h = local_ts.hour + local_ts.minute / 60
                        delta = local_h if local_h < 12 else local_h - 24
                        brightness_data.append({
                            'time': local_ts.strftime('%H:%M'),
                            'value': round(avg_b, 1),
                            'sort_key': utc_ts.isoformat(),
                            'delta': round(delta, 2),
                        })
                except Exception:
                    pass
            brightness_data.sort(key=lambda x: x['sort_key'])
        except Exception as e:
            print(f"Starcam brightness query failed: {e}")

        from routes.camera import render_starcam_night
        html += render_starcam_night(evening_date, stacked, brightness_data)
    return html


def _route_skycam_clouds(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    s3 = s3_client()
    days = []
    today = datetime.utcnow()
    miss_streak = 0
    for back in range(0, 365):
        d = today - timedelta(days=back)
        ymd_path = d.strftime("%Y/%m/%d")
        ymd_flat = d.strftime("%Y%m%d")
        prefix = f"skycam/videos/{ymd_path}/"
        try:
            resp = s3.list_objects_v2(Bucket=GARDENCAM_BUCKET, Prefix=prefix)
        except Exception:
            resp = {}
        hours = []
        for obj in resp.get("Contents", []):
            k = obj["Key"]
            name = k.rsplit("/", 1)[-1]
            # sky_YYYYMMDD_HH.mp4: the per-hour clips
            if not (name.startswith(f"sky_{ymd_flat}_") and name.endswith(".mp4")):
                continue
            tag = name[len(f"sky_{ymd_flat}_"):-len(".mp4")]
            if not (len(tag) == 2 and tag.isdigit()):
                continue   # skip _daily, _combined, _night, etc.
            hours.append({
                "hh":      tag,
                "url":     s3.generate_presigned_url(
                              'get_object',
                              Params={'Bucket': GARDENCAM_BUCKET, 'Key': k},
                              ExpiresIn=stable_expires(14400)),
                "size_mb": round(obj["Size"] / 1024 / 1024, 1),
            })
        if hours:
            hours.sort(key=lambda h: h["hh"])
            days.append({
                "date":  d.strftime("%Y-%m-%d"),
                "hours": hours,
            })
            miss_streak = 0
        else:
            miss_streak += 1
            if miss_streak > 60:
                break
    days.reverse()  # oldest first for chronological playback

    from routes.camera import render_clouds_movie
    return {
        'statusCode': 200,
        'body': render_clouds_movie(days),
        'headers': {'Content-Type': 'text/html; charset=utf-8'},
    }


def _route_skycam_play(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    query_params = event.get('queryStringParameters', {}) or {}
    s3 = s3_client()

    # Find the video to play: ?key=... or default to today's combined, falling back to daily
    video_key = query_params.get('key', '')
    if not video_key:
        today = datetime.utcnow()
        date_str = today.strftime('%Y%m%d')
        combined_key = f"skycam/videos/{today.strftime('%Y/%m/%d')}/sky_{date_str}_combined.mp4"
        daily_key = f"skycam/videos/{today.strftime('%Y/%m/%d')}/sky_{date_str}_daily.mp4"
        try:
            s3.head_object(Bucket=GARDENCAM_BUCKET, Key=combined_key)
            video_key = combined_key
        except Exception:
            video_key = daily_key

    try:
        s3.head_object(Bucket=GARDENCAM_BUCKET, Key=video_key)
        video_url = s3.generate_presigned_url(
            'get_object', Params={'Bucket': GARDENCAM_BUCKET, 'Key': video_key},
            ExpiresIn=stable_expires(7200))
        basename = video_key.rsplit('/', 1)[-1].replace('.mp4', '').replace('sky_', '')

        # Find the hourly segments for the clock overlay (convert UTC → London)
        from zoneinfo import ZoneInfo
        hours = []
        video_basename = video_key.rsplit('/', 1)[-1]
        is_multi = any(x in video_basename for x in ['_daily', '_combined', '_night'])

        if is_multi:
            # Daily/combined: list all hourly segments for the clock
            day_prefix = video_key.rsplit('/', 1)[0] + '/'
            try:
                resp = s3.list_objects_v2(Bucket=GARDENCAM_BUCKET, Prefix=day_prefix)
                for obj in sorted(resp.get('Contents', []), key=lambda o: o['Key']):
                    k = obj['Key']
                    if k.endswith('.mp4') and not any(x in k for x in ['_daily', '_combined', '_night']):
                        b = k.rsplit('/', 1)[-1].replace('.mp4', '').replace('sky_', '')
                        try:
                            h = datetime.strptime(b, '%Y%m%d_%H').replace(tzinfo=timezone.utc)
                            local_h = h.astimezone(ZoneInfo("Europe/London"))
                            hours.append(local_h.hour)
                        except ValueError:
                            pass
            except Exception:
                pass
        else:
            # Single hourly video: just that hour
            b = video_basename.replace('.mp4', '').replace('sky_', '')
            try:
                h = datetime.strptime(b, '%Y%m%d_%H').replace(tzinfo=timezone.utc)
                local_h = h.astimezone(ZoneInfo("Europe/London"))
                hours.append(local_h.hour)
            except ValueError:
                pass

        from routes.camera import render_skycam_player
        html += render_skycam_player(video_url, basename, hours)
    except Exception as e:
        print(f"Error loading video for player: {e}")
        html += '<p style="color:#888; text-align:center; margin-top:3rem;">No daily video available yet today.</p>'
    return html


def _route_srfcplus(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {'Content-Type': 'text/html', 'WWW-Authenticate': 'Basic realm="SRFC Plus"'}
        }
    srfc_cookie = get_srfcplus_cookie()
    if not srfc_cookie:
        html = render_srfcplus_setup_page('No session cookie saved yet.')
    else:
        proxied, err = fetch_srfcplus_homepage(srfc_cookie)
        if err == 'expired':
            html = render_srfcplus_setup_page('Session expired: please paste a fresh cookie.')
        elif err:
            html = render_srfcplus_setup_page(f'Could not reach portal: {err}')
        else:
            return {'statusCode': 200, 'body': proxied, 'headers': {'Content-Type': 'text/html; charset=utf-8'}}
    return html


def _route_srfcplus_update_cookie(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {'Content-Type': 'text/html', 'WWW-Authenticate': 'Basic realm="SRFC Plus"'}
        }
    if event.get('requestContext', {}).get('http', {}).get('method') == 'POST' or event.get('httpMethod') == 'POST':
        form_body = event.get('body') or ''
        import urllib.parse as _up
        params = dict(_up.parse_qsl(form_body))
        new_cookie = params.get('cookie', '').strip()
        if new_cookie:
            save_srfcplus_cookie(new_cookie)
            return {'statusCode': 302, 'body': '', 'headers': {'Location': '/srfcplus'}}
        html = render_srfcplus_setup_page('No cookie provided: please paste the cookie string.')
    else:
        html = render_srfcplus_setup_page()
    return html


def _route_srfcplus_bookings(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': json.dumps({'error': 'Unauthorized'}),
            'headers': {'Content-Type': 'application/json', 'WWW-Authenticate': 'Basic realm="SRFC Plus"'}
        }
    srfc_cookie = get_srfcplus_cookie()
    if not srfc_cookie:
        return {'statusCode': 200, 'body': json.dumps({'error': 'No session cookie: visit /srfcplus/update-cookie'}), 'headers': {'Content-Type': 'application/json'}}
    return {
        'statusCode': 200,
        'body': json.dumps(fetch_srfcplus_bookings(srfc_cookie, sport='padel')),
        'headers': {'Content-Type': 'application/json'}
    }


def _route_root(rq):
    event, context, path, route = rq.event, rq.context, rq.path, rq.route
    stage, host, root, ip = rq.stage, rq.host, rq.root, rq.ip
    headers, fav, start_time = rq.headers, rq.fav, rq.start_time
    html = ''
    html += render_contents_page()
    return html


# ---------------------------------------------------------------------------
# The route table.
#
# This replaced a 2,700-line if/elif chain. Two structures, because the chain
# encoded two different things:
#
#   _ROUTES_EXACT    whole-path equality -- a dict, so order is irrelevant
#   _ROUTES_PATTERN  prefix and regex matches -- a LIST, because order IS the
#                    semantics: /skycam/player is an exact route but
#                    /skycam/play is a prefix, and the first match wins.
#
# Exact matches are tried first, so an exact route ALWAYS beats a pattern.
# Three routes genuinely overlap -- /skycam/player and /skycam/player-poc sit
# under the /skycam/play prefix, /starcam/player under /starcam/play -- and in
# the original chain each exact branch appeared before its competing prefix,
# so exact won there too. Behaviour is preserved; test_route_table.py pins
# that list, and fails if a new overlap appears whose ordering nobody checked.
#
# Handlers take the request bundle and return either a complete response
# dict (returned as-is) or an HTML string (wrapped by the epilogue below).
# ---------------------------------------------------------------------------

def _route_ytpods(rq):
    """Peter's Video Guide (once The Tube Times): a listings page of Peter's YouTube subscriptions.

    ytpods (~/ytpods) pre-renders the whole page daily and uploads it to
    GARDENCAM_BUCKET/ytpods/index.html, so this route only serves it. Private,
    behind the house password like /my-contents; layout and content changes
    belong in ~/ytpods, not here.
    """
    return _serve_ytpods(rq, 'ytpods/index.html')


_YTPODS_BACK = re.compile(r'/ytpods/back/([1-9][0-9]{0,2})')


def _route_ytpods_back(rq):
    """An older week of the Video Guide, /ytpods/back/<N> for N in 1..999."""
    n = _YTPODS_BACK.fullmatch(rq.route).group(1)
    return _serve_ytpods(rq, f'ytpods/back/{n}.html')


def _route_ytpods_radio(rq):
    """PVG Radio: BBC Radio 3 Unwind picks, rendered and uploaded from ora by
    ~/ytpods/radio/render.py to ytpods/radio/index.html. Deliberately not under
    ytpods/back/, which pip syncs with --delete."""
    return _serve_ytpods(rq, 'ytpods/radio/index.html')


_YTPODS_RADIO_DAY = re.compile(r'/ytpods/radio/(20[0-9]{2}-[01][0-9]-[0-3][0-9])')


def _route_ytpods_radio_day(rq):
    """A past day of PVG Radio, /ytpods/radio/YYYY-MM-DD."""
    d = _YTPODS_RADIO_DAY.fullmatch(rq.route).group(1)
    return _serve_ytpods(rq, f'ytpods/radio/{d}.html')


def _serve_ytpods(rq, key):
    if not check_basic_auth(rq.event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {'Content-Type': 'text/html',
                        'Cache-Control': 'no-store',
                        'WWW-Authenticate': 'Basic realm="Private contents"'}
        }
    try:
        obj = s3_client().get_object(Bucket=GARDENCAM_BUCKET, Key=key)
        body = obj['Body'].read().decode('utf-8')
    except s3_client().exceptions.NoSuchKey:
        return {
            'statusCode': 404,
            'body': '<html><body><h1>No such edition of the Video Guide</h1></body></html>',
            'headers': {'Content-Type': 'text/html; charset=utf-8',
                        'Cache-Control': 'no-store'}
        }
    except Exception as e:
        print(f'ytpods fetch failed: {e}')
        return {
            'statusCode': 503,
            'body': '<html><body><h1>The Video Guide is not available right now</h1></body></html>',
            'headers': {'Content-Type': 'text/html; charset=utf-8',
                        'Cache-Control': 'no-store'}
        }
    return {
        'statusCode': 200,
        'body': body,
        'headers': {'Content-Type': 'text/html; charset=utf-8',
                    'Cache-Control': 'no-store'}
    }


def _route_ytpods_refresh(rq):
    """POST: ask pip to recompile the Video Guide now.

    Writes a marker object; a timer on pip (ytpods) polls its LastModified
    every minute, recompiles and re-uploads ytpods/index.html. Debounced: a
    marker under 60 s old is left alone, so repeated clicks cost nothing.
    """
    bad = _ytpods_post_guard(rq)
    if bad:
        return bad
    key = 'ytpods/refresh-request'
    now = datetime.now(timezone.utc)
    s3 = s3_client()
    try:
        last = s3.head_object(Bucket=GARDENCAM_BUCKET, Key=key)['LastModified']
        fresh = (now - last).total_seconds() < 60
    except Exception:
        fresh = False
    if not fresh:
        ip = (rq.headers.get('X-Forwarded-For') or rq.headers.get('x-forwarded-for') or '').split(',')[0].strip()
        s3.put_object(Bucket=GARDENCAM_BUCKET, Key=key,
                      Body=json.dumps({'t': int(now.timestamp()), 'ip': ip,
                                       'seen': _ytpods_ids((_ytpods_json(rq, 64 * 1024) or {}).get('seen'))}).encode(),
                      ContentType='application/json')
    return {'statusCode': 202, 'body': '{"ok": true}',
            'headers': {'Content-Type': 'application/json', 'Cache-Control': 'no-store'}}


_YT_ID = re.compile(r'[A-Za-z0-9_-]{11}')


def _ytpods_post_guard(rq):
    """401 without the house password, 405 for anything but POST, else None."""
    event = rq.event
    if not check_basic_auth(event, GARDENCAM_PASSWORD):
        return {
            'statusCode': 401,
            'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
            'headers': {'Content-Type': 'text/html',
                        'Cache-Control': 'no-store',
                        'WWW-Authenticate': 'Basic realm="Private contents"'}
        }
    method = ((event.get('requestContext') or {}).get('http') or {}).get('method') \
        or event.get('httpMethod', '')
    if method != 'POST':
        return {'statusCode': 405, 'body': '{"ok": false}',
                'headers': {'Content-Type': 'application/json', 'Allow': 'POST',
                            'Cache-Control': 'no-store'}}
    return None


def _ytpods_json(rq, limit):
    """The POST body as a dict, or None if it is too big or not a JSON object."""
    body = rq.event.get('body') or ''
    try:
        raw = base64.b64decode(body) if rq.event.get('isBase64Encoded') else body.encode('utf-8')
        if len(raw) > limit:
            return None
        data = json.loads(raw.decode('utf-8'))
    except (ValueError, UnicodeDecodeError):
        return None
    return data if isinstance(data, dict) else None


def _ytpods_ok(status=202):
    return {'statusCode': status, 'body': '{"ok": true}' if status < 400 else '{"ok": false}',
            'headers': {'Content-Type': 'application/json', 'Cache-Control': 'no-store'}}


def _ytpods_ids(v, cap=500):
    """Valid YouTube video ids from a list, deduplicated, at most `cap`."""
    if not isinstance(v, list):
        return []
    return list(dict.fromkeys(i for i in v if isinstance(i, str) and _YT_ID.fullmatch(i)))[:cap]


def _route_ytpods_read(rq):
    """POST {"seen": [videoId, ...], "t": ms}: union the ids into ytpods/seen.json.

    The page beacons a single id when one is read and its whole localStorage
    set (<= 500) on every open, so this is a set union and a no-op when nothing
    is new. ytpods' compile on pip reads and rewrites the same object (also a
    union), so a race between the two can only lose ids the page will resend.
    """
    bad = _ytpods_post_guard(rq)
    if bad:
        return bad
    data = _ytpods_json(rq, 64 * 1024)
    if data is None:
        return _ytpods_ok(400)
    ids = _ytpods_ids(data.get('seen'))
    if not ids:
        return _ytpods_ok()
    key = 'ytpods/seen.json'
    s3 = s3_client()
    try:
        stored = json.loads(s3.get_object(Bucket=GARDENCAM_BUCKET, Key=key)['Body'].read())
    except s3.exceptions.NoSuchKey:
        stored = []
    except Exception as e:   # never overwrite the set with a partial one
        print(f'ytpods seen.json read failed: {e}')
        return _ytpods_ok(503)
    if not isinstance(stored, list):
        print('ytpods seen.json is not a list; leaving it alone')
        return _ytpods_ok(503)
    have = set(stored)
    new = [i for i in ids if i not in have]
    if new:
        s3.put_object(Bucket=GARDENCAM_BUCKET, Key=key,
                      Body=json.dumps(sorted(have | set(new)), indent=1).encode(),
                      ContentType='application/json', CacheControl='no-store')
    return _ytpods_ok()


def _route_ytpods_rate(rq):
    """POST {"ratings": {videoId: {"funny": 1-5, "bait": "yes"|"no", "t": ms}}}.

    Each valid entry overwrites ytpods/ratings/<id>.json with {funny?, bait?, t};
    ytpods' compile syncs that prefix. The page resends every rating on every
    open, so an entry whose stored t equals the sent t is skipped.
    """
    bad = _ytpods_post_guard(rq)
    if bad:
        return bad
    data = _ytpods_json(rq, 32 * 1024)
    if data is None or not isinstance(data.get('ratings'), dict):
        return _ytpods_ok(400)
    s3 = s3_client()
    for vid, r in list(data['ratings'].items())[:200]:
        if not (isinstance(vid, str) and _YT_ID.fullmatch(vid) and isinstance(r, dict)):
            continue
        t = r.get('t')
        if not isinstance(t, int) or isinstance(t, bool):
            continue
        out = {}
        f = r.get('funny')
        if isinstance(f, int) and not isinstance(f, bool) and 1 <= f <= 5:
            out['funny'] = f
        if r.get('bait') in ('yes', 'no'):
            out['bait'] = r['bait']
        if not out:
            continue
        out['t'] = t
        key = f'ytpods/ratings/{vid}.json'
        try:
            if json.loads(s3.get_object(Bucket=GARDENCAM_BUCKET, Key=key)['Body'].read()).get('t') == t:
                continue
        except Exception:
            pass
        s3.put_object(Bucket=GARDENCAM_BUCKET, Key=key, Body=json.dumps(out).encode(),
                      ContentType='application/json')
    return _ytpods_ok()


_YTPODS_ASSETS = {
    '/ytpods/manifest.webmanifest': ('ytpods/manifest.webmanifest', 'application/manifest+json'),
    '/ytpods/icon-192.png': ('ytpods/icon-192.png', 'image/png'),
    '/ytpods/icon-512.png': ('ytpods/icon-512.png', 'image/png'),
}


def _route_ytpods_asset(rq):
    """The Video Guide's web-app manifest and icons, so it installs as its
    own phone app. Deliberately WITHOUT auth: Chrome fetches these with no
    credentials, and behind auth the install silently falls back to the
    main site's app. Nothing in them is private.
    """
    key, ctype = _YTPODS_ASSETS[rq.route]
    try:
        data = s3_client().get_object(Bucket=GARDENCAM_BUCKET, Key=key)['Body'].read()
    except Exception as e:
        print(f'ytpods asset fetch failed: {key}: {e}')
        return {'statusCode': 404, 'body': 'not found',
                'headers': {'Content-Type': 'text/plain', 'Cache-Control': 'no-store'}}
    headers = {'Content-Type': ctype, 'Cache-Control': 'public, max-age=3600'}
    if ctype.startswith('image/'):
        return {'statusCode': 200, 'headers': headers, 'isBase64Encoded': True,
                'body': base64.b64encode(data).decode('ascii')}
    return {'statusCode': 200, 'headers': headers, 'body': data.decode('utf-8')}


# Home-screen apps, one per section, so a phone can install each as its own
# app beside the main site's. Each gets a manifest whose id and scope are the
# section, and icons drawn by tools/make-app-icons.py (the section's letter
# over the red tick). Manifest and icons are served WITHOUT auth even for a
# private section: Chrome fetches them with no credentials, and behind auth
# the install silently falls back to the main app. /ytpods serves its own.
_APP_SECTIONS = {
    '/astro':     {'name': 'Astronomy', 'short_name': 'Astro', 'icon': 'astro'},
    # rev: a new app identity (manifest URL and id). Bump it when a phone's
    # Chrome holds a stale install record ("already installed", no app in
    # the drawer, and Google's WebAPK server never fetches the manifest).
    '/groceries': {'name': 'Groceries', 'short_name': 'Groceries', 'icon': 'groceries', 'rev': '2'},
    '/pi-fleet':  {'name': 'Pi Fleet', 'short_name': 'Pi Fleet', 'icon': 'pi-fleet'},
    '/my-contents': {'name': 'My contents', 'short_name': 'My contents', 'icon': 'my-contents', 'rev': '2'},
    # The public home, just the tick. Its scope is /contents, NOT /: an
    # installed app scoped to the whole site makes Chrome on Android treat
    # every page as "already installed", and no section app will install
    # (found 2026-10-16: groceries and my-contents both refused until the
    # / app was removed).
    '/contents':  {'name': 'Peter Grecian', 'short_name': 'Peter G', 'icon': 'site'},
}
_APP_THEME = '#000000'
_APP_ICON_B64 = {}


def _app_manifest_leaf(app):
    rev = app.get('rev')
    return f'manifest-{rev}.webmanifest' if rev else 'manifest.webmanifest'


def _app_section_of(route):
    if route in ('', '/'):                     # the same page as /contents
        return '/contents'
    for section in _APP_SECTIONS:
        if route == section or route.startswith(section + '/'):
            return section
    return None


def _route_app_manifest(rq):
    section = rq.route.rsplit('/', 1)[0]
    app = _APP_SECTIONS[section]
    home = section
    manifest = {
        'id': f"{home}?app={app['rev']}" if app.get('rev') else home,
        'scope': home, 'start_url': home,
        'name': app['name'], 'short_name': app['short_name'],
        'display': 'standalone',
        'background_color': _APP_THEME, 'theme_color': _APP_THEME,
        'icons': [
            {'src': f'{section}/app-icon-192.png', 'sizes': '192x192', 'type': 'image/png', 'purpose': 'any'},
            {'src': f'{section}/app-icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'any'},
            {'src': f'{section}/app-icon-512.png', 'sizes': '512x512', 'type': 'image/png', 'purpose': 'maskable'},
        ],
    }
    return {'statusCode': 200, 'body': json.dumps(manifest),
            'headers': {'Content-Type': 'application/manifest+json',
                        'Cache-Control': 'public, max-age=3600'}}


def _route_app_icon(rq):
    section, leaf = rq.route.rsplit('/', 1)
    size = leaf[len('app-icon-'):-len('.png')]
    fname = f"app-{_APP_SECTIONS[section]['icon']}-{size}.png"
    b64 = _APP_ICON_B64.get(fname)
    if b64 is None:
        with open(fname, 'rb') as f:
            b64 = _APP_ICON_B64[fname] = base64.b64encode(f.read()).decode('ascii')
    return {'statusCode': 200, 'isBase64Encoded': True, 'body': b64,
            'headers': {'Content-Type': 'image/png',
                        'Cache-Control': 'public, max-age=86400'}}


_ROUTES_EXACT = {
    '/favicon.ico': _route_favicon_ico,
    '/favicon.png': _route_favicon_png,
    '/tick.png': _route_favicon_png,
    '/favicon.svg': _route_favicon_svg,
    '/robots.txt': _route_robots_txt,
    '/event': _route_event,
    '/gitinfo': _route_gitinfo,
    '/cv': _route_cv,
    '/contents': _route_contents,
    '/my-contents': _route_my_contents,
    '/groceries': _route_groceries,
    '/ytpods': _route_ytpods,
    '/ytpods/refresh': _route_ytpods_refresh,
    '/ytpods/read': _route_ytpods_read,
    '/ytpods/rate': _route_ytpods_rate,
    '/ytpods/radio': _route_ytpods_radio,
    '/ytpods/manifest.webmanifest': _route_ytpods_asset,
    '/ytpods/icon-192.png': _route_ytpods_asset,
    '/ytpods/icon-512.png': _route_ytpods_asset,
    '/biog': _route_biog,
    '/ai-memory': _route_ai_memory,
    '/site-test': _route_site_test,
    '/privacy': _route_privacy,
    '/gardencam': _route_gardencam,
    '/skycam/build-info': _route_skycam_build_info,
    '/skycam/timelapse': _route_skycam_timelapse,
    '/skycam/timelapse-day': _route_skycam_timelapse_day,
    '/skycam/player-poc': _route_skycam_player_poc,
    '/skycam/player': _route_skycam_player,
    '/skycam': _route_skycam,
    '/lambda-stats/data': _route_lambda_stats_data,
    '/lambda-stats': _route_lambda_stats,
    '/memspeed': _route_memspeed,
    '/rcr': _route_rcr,
    '/us-vs-the-machines': _route_us_vs_the_machines,
    '/gotg/manifest.json': _route_gotg_manifest_json,
    '/gotg': _route_gotg,
    '/stereo': _route_stereo,
    '/stereo-nav': _route_stereo_nav,
    '/manim': _route_manim,
    '/pi-fleet': _route_pi_fleet,
    '/t3': _route_t3,
    '/springcam': _route_springcam,
    '/astro': _route_astro,
    '/astro/brightness-history': _route_astro_brightness_history,
    '/astro/hardware': _route_astro_hardware,
    '/astro/project': _route_astro_project,
    '/astro/big-picture': _route_astro_latest,
    '/astro/latest': _route_astro_latest_moved,
    '/astro/starcam': _route_astro_starcam,
    '/starcam': _route_starcam,
    '/starcam/nights': _route_starcam,
    '/starcam/nights/all': _route_starcam,
    '/starcam/timelapse': _route_starcam_timelapse,
    '/starcam/timelapse-day': _route_starcam_timelapse_day,
    '/starcam/player': _route_starcam_player,
    '/skycam/starcam': _route_skycam_starcam,
    '/skycam/clouds': _route_skycam_clouds,
    '/srfcplus': _route_srfcplus,
    '/srfcplus/update-cookie': _route_srfcplus_update_cookie,
    '/srfcplus/bookings': _route_srfcplus_bookings,
    '': _route_root,
    '/': _route_root,
}

for _section, _app in _APP_SECTIONS.items():
    _ROUTES_EXACT[f'{_section}/{_app_manifest_leaf(_app)}'] = _route_app_manifest
    _ROUTES_EXACT[f'{_section}/app-icon-192.png'] = _route_app_icon
    _ROUTES_EXACT[f'{_section}/app-icon-512.png'] = _route_app_icon

_ROUTES_PATTERN = [
    (_PRED, lambda route: _YTPODS_BACK.fullmatch(route), _route_ytpods_back),
    (_PRED, lambda route: _YTPODS_RADIO_DAY.fullmatch(route), _route_ytpods_radio_day),
    (_PREFIX, '/calendaralarm', _route_calendaralarm),
    (_PREFIX, '/glacier', _route_glacier),
    (_PREFIX, '/gardencam/capture', _route_gardencam_capture),
    (_PREFIX, '/gardencam/stats', _route_gardencam_stats),
    (_PREFIX, '/gardencam/fullres', _route_gardencam_fullres),
    (_PREFIX, '/gardencam/display', _route_gardencam_display),
    (_PREFIX, '/gardencam/gallery', _route_gardencam_gallery),
    (_PREFIX, '/gardencam/s3-stats', _route_gardencam_s3_stats),
    (_PREFIX, '/memspeed/upload', _route_memspeed_upload),
    (_PREFIX, '/memspeed/download', _route_memspeed_download),
    (_PREFIX, '/memspeed/data', _route_memspeed_data),
    (_PREFIX, '/springcam/gallery', _route_springcam_gallery),
    (_PREFIX, '/springcam/videos', _route_springcam_videos),
    (_PREFIX, '/springcam/play', _route_springcam_play),
    (_PREFIX, '/springcam/fullres', _route_springcam_fullres),
    (_PRED, lambda route: route.endswith('/astro/color-max-test') or route.endswith('/astro/colour-max-test'), _route_x48),
    (_PRED, lambda route: re.search(r'/astro/(?:photos|showcase)(?:/([a-z0-9-]+))?/?$', route), _route_x49),
    (_PRED, lambda route: re.search(r'/astro/transients(?:/([a-z0-9-]+))?/?$', route), _route_x50),
    (_PRED, lambda route: re.search(r'/astro/notes(?:/([a-z0-9-]+))?/?$', route), _route_x56),
    (_PRED, lambda route: re.search(r'/astro/(firstscope)/?$', route), _route_x57),
    (_PRED, lambda route: re.search(r'/astro/storage(/\d{4}-\d{2})?/?$', route), _route_x51),
    (_PRED, lambda route: re.search(r'/astro/disks/?$', route), _route_x52),
    (_PRED, lambda route: re.search(r'/astro/eclipticam/(v3w|hq16|history)/?$', route), _route_eclipticam_subpage),
    (_PRED, lambda route: _ECLIPTICAM_OLD.search(route), _route_astro_eclipticam_moved),
    (_PRED, lambda route: re.search( r'/astro/(astrocam|canon|firstscope|eclipticam(?:-v1|-v3w|/v3w|/hq16|/v1))/night/(\d{4}-\d{2}-\d{2})/player/?$', route), _route_x54),
    (_PRED, lambda route: re.search(r'/astro/(astrocam|eclipticam/(?:v3w|hq16|v1)|canon|firstscope)' r'(?:/night/\d{4}-\d{2}-\d{2}|/week/\d{4}-\d{2}-\d{2}' r'|/results|/month/\d{4}-\d{2}|/all|/nights|/dark)?/?$', route), _route_x55),
    (_PREFIX, '/starcam/night/', _route_starcam_night),
    (_PREFIX, '/starcam/gallery', _route_starcam_gallery),
    (_PREFIX, '/starcam/videos', _route_starcam_videos),
    (_PREFIX, '/starcam/play', _route_starcam_play),
    (_PREFIX, '/starcam/fullres', _route_starcam_fullres),
    (_PREFIX, '/skycam/gallery', _route_skycam_gallery),
    (_PREFIX, '/skycam/fullres', _route_skycam_fullres),
    (_PREFIX, '/skycam/videos', _route_skycam_videos),
    (_PREFIX, '/skycam/starcam/night', _route_skycam_starcam_night),
    (_PREFIX, '/skycam/play', _route_skycam_play),
]


# Requests that do not earn a DynamoDB write. log_connection used to run
# before any routing, so every favicon fetch, robots.txt, and bot probe for
# /wp-login.php bought one -- on 100% of invocations. That meter scales with
# a flood exactly as the invocation meter does, which is the liability: an
# attacker drives Lambda, DynamoDB and CloudWatch at once.
#
# An unclaimed path (404) is skipped too, by handler being None. Nothing goes
# dark: _access_log() still emits a CloudWatch line per request, with path,
# status, IP and user-agent, so scanners remain visible where they are cheap
# to record rather than where each sighting costs a write.
_UNLOGGED_ROUTES = frozenset({
    _route_favicon_ico,
    _route_favicon_png,     # also serves /tick.png
    _route_favicon_svg,
    _route_robots_txt,
})


# Everything kept off the public /contents answers only to the password. The
# flags in site-contents.json are navigation and enforce nothing, so this set is
# the enforcement. It holds handlers, not paths, so every URL form that resolves
# to one (stage prefix, subpath) is covered. Deliberately out: /pi-fleet (public
# by decision) and /gotg/manifest.json (Chrome fetches a manifest without
# credentials, so a locked one could not install). /rcr and /us-vs-the-machines
# only redirect to their own Lambda URLs: this hides the link, not those apps.
_PASSWORD_ROUTES = frozenset({
    _route_cv,
    _route_gotg,
    _route_lambda_stats,
    _route_lambda_stats_data,
    _route_manim,
    _route_rcr,
    _route_site_test,
    _route_springcam,
    _route_springcam_fullres,
    _route_springcam_gallery,
    _route_springcam_play,
    _route_springcam_videos,
    _route_us_vs_the_machines,
})


def _resolve_route(route):
    """The route -> handler lookup. Returns None for an unclaimed path (404)."""
    handler = _ROUTES_EXACT.get(route)
    if handler is not None:
        return handler
    for kind, key, handler in _ROUTES_PATTERN:
        if kind is _PREFIX:
            if route.startswith(key):
                return handler
        elif key(route):
            return handler
    return None


# Every page except home carries a backlink to its parent at the top. It is
# injected here, once, rather than written into ~60 page renderers: those
# grew one at a time, and most put the link only in a footer under a long
# grid of thumbnails, or forgot it. A page that already draws its own top
# backlink is left alone.
_HOME_ROUTES = frozenset({'', '/', '/contents'})
_BACKLINK_LABELS = {'/': 'Home', '/astro': 'Astro',
                    '/astro/eclipticam/v3w': 'Wide camera',
                    '/astro/eclipticam/hq16': 'Narrow camera',
                    '/astro/eclipticam/v1': 'v1 camera',
                    '/my-contents': 'My contents'}
_BACKLINK_HTML = ('<nav class="site-back" style="font-family:var(--font,sans-serif);'
                  'font-size:0.85rem;padding:0.6rem 1rem 0;text-align:left;">'
                  '<a href="{href}" style="color:var(--accent,#007AFF);'
                  'text-decoration:none;">&larr; {label}</a></nav>')
_BODY_OPEN = re.compile(r'<body\b[^>]*>', re.I)
# Fragment pages are wrapped as <html><head>...</body></html> with neither
# <body> nor </head>; the browser opens the body at the first element that
# cannot live in a head, so that is where the link goes.
_HEAD_ONLY = re.compile(
    r'\s+|<!--.*?-->|<!doctype[^>]*>|</?(?:html|head)\b[^>]*>'
    r'|<(?:link|meta|base)\b[^>]*>'
    r'|<(script|style|title|noscript)\b.*?</\1\s*>', re.I | re.S)


def _body_start(body):
    m = _BODY_OPEN.search(body)
    if m:
        return m.end()
    pos = 0
    while (m := _HEAD_ONLY.match(body, pos)) and m.end() > pos:
        pos = m.end()
    return pos if pos < len(body) else None
_FIRST_LINK_TEXT = re.compile(r'<a\b[^>]*>\s*([^<]{0,12})', re.I)


# Routes that only redirect: never a backlink's target.
_REDIRECT_ONLY = frozenset({'/astro/eclipticam'})


def _parent_route(route):
    """The nearest ancestor path that is itself a page; '/' at the top.

    Walking up segment by segment skips path levels that are not pages,
    e.g. /astro/astrocam/night/2026-10-07 -> /astro/astrocam, since
    /astro/astrocam/night is not a route.
    """
    parts = route.rstrip('/').split('/')
    while len(parts) > 2:
        parts.pop()
        candidate = '/'.join(parts)
        if candidate in _REDIRECT_ONLY:
            continue
        if _resolve_route(candidate) is not None:
            return candidate
    return '/'


def _with_backlink(route, response, private=False):
    """Insert the parent backlink at the top of an HTML 200 response's body.

    `private` is a request that authenticated: its page is a private one, so
    a top-level page links up to /my-contents, the private home, not to /.
    """
    if route in _HOME_ROUTES or route == '/my-contents' or response.get('statusCode') != 200:
        return response
    if response.get('isBase64Encoded'):
        return response
    hdrs = response.get('headers') or {}
    ctype = hdrs.get('Content-Type') or hdrs.get('content-type') or ''
    body = response.get('body')
    if 'text/html' not in ctype or not isinstance(body, str):
        return response
    at = _body_start(body)
    if at is None:
        return response
    # A renderer's own top nav counts only if it sits above the heading: on
    # a page with an empty grid the footer backlink is the first link.
    first = _FIRST_LINK_TEXT.search(body, at)
    h1 = body.find('<h1', at)
    if first and first.group(1).lstrip().startswith(('&larr;', '←')) \
            and (h1 < 0 or first.start() < h1):
        return response
    parent = _parent_route(route)
    if private and parent == '/':
        parent = '/my-contents'
    label = _BACKLINK_LABELS.get(parent) or \
        parent.rsplit('/', 1)[-1].replace('-', ' ').capitalize()
    link = _BACKLINK_HTML.format(href=parent, label=label)
    return {**response, 'body': body[:at] + link + body[at:]}


_HEAD_OPEN = re.compile(r'<head\b[^>]*>', re.I)


# One text size for /astro and everything under it: 0.85rem of a 16.8px root,
# the size of the hub's intro (Peter 2027-01-01). Headings stay larger. New
# text rules in routes/astro*.py should say 0.85rem or nothing.
_ASTRO_TEXT_CSS = ('<style>:root{font-size:16.8px}body{font-size:0.85rem}'
                   ':where(button,select,input,textarea){font-size:inherit}'
                   # The night player is shared with /skycam (21px root), so its
                   # text is set here, and its phone buttons stay 44px tall.
                   '.filename,.time,.help,.controls.compact button,'
                   '.marker::after{font-size:0.85rem}'
                   '@media (max-width:700px){.controls:not(.compact) button,'
                   '.controls:not(.compact) select{min-height:44px}}</style>')


def _with_app_manifest(route, response):
    """Link a section's app manifest into the head of its HTML pages."""
    section = _app_section_of(route)
    if section is None or response.get('statusCode') != 200 or response.get('isBase64Encoded'):
        return response
    hdrs = response.get('headers') or {}
    body = response.get('body')
    if 'text/html' not in (hdrs.get('Content-Type') or hdrs.get('content-type') or '') \
            or not isinstance(body, str) or 'rel="manifest"' in body:
        return response
    m = _HEAD_OPEN.search(body)
    if not m:
        return response
    tags = (f'<link rel="manifest" href="{section}/{_app_manifest_leaf(_APP_SECTIONS[section])}">'
            f'<meta name="theme-color" content="{_APP_THEME}">'
            f'<link rel="apple-touch-icon" href="{section}/app-icon-192.png">')
    body = body[:m.end()] + tags + body[m.end():]
    if section == '/astro':
        # Last in the head, so it wins over the site-wide 21px root.
        body = body.replace('</head>', _ASTRO_TEXT_CSS + '</head>', 1)
    return {**response, 'body': body}


def _route_of(event):
    """The stage-stripped route, as _dispatch computes it."""
    path = event.get('rawPath') or event.get('path') or ''
    stage = (event.get('requestContext') or {}).get('stage') or ''
    if stage:
        if path in (f'/{stage}', f'/{stage}/'):
            return '/'
        if path.startswith(f'/{stage}/'):
            return path[len(stage) + 1:]
    return path


def lambda_handler(event, context):
    """Thin wrapper: time the dispatch, then emit the access log line.

    The dispatcher returns from ~64 places, so the single exit point that a
    per-request log needs has to live out here rather than at its end.
    """
    import time
    wrapper_start = time.time()
    try:
        response = _dispatch(event, context)
    except Exception as e:
        _access_log(event, context, None, (time.time() - wrapper_start) * 1000, error=e)
        raise
    if isinstance(response, dict):
        headers = event.get('headers') or {}
        private = bool(headers.get('Authorization') or headers.get('authorization'))
        response = _with_backlink(_route_of(event), response, private)
        response = _with_app_manifest(_route_of(event), response)
    _access_log(event, context, response, (time.time() - wrapper_start) * 1000)
    if BOTO3_AVAILABLE:
        visitor_alert.check(event, _route_of(event), response, dynamodb_resource)
    return response


def _dispatch(event, context):
    import time
    start_time = time.time()

    html = ""
    fav = FAVICON_TAGS
    status_code = 200

    # Handle both REST API and HTTP API (v2) event formats
    if 'rawPath' in event:
        # HTTP API v2 format
        path = event['rawPath']
        stage = event.get('requestContext', {}).get('stage', 'default')
        host = event.get('headers', {}).get('host', '')
    else:
        # REST API format
        path = event['path']
        stage = event['requestContext']['stage']
        host = event['headers']['Host']
    root=f'https://{host}/{stage}'

    # `route` is `path` with the API Gateway stage prefix removed, and is the
    # ONLY thing the dispatch table matches on. Every branch used to spell its
    # URL twice, `path == f'/{stage}/cv' or path == '/cv'`, because the site
    # is reachable both through the stage URL and through the Cloudflare
    # hostname. Normalising once here removes that duplication and the whole
    # class of bug where only one of the two forms got a new route.
    #
    # Branch BODIES still use `path`, deliberately: several of them slice the
    # URL for an image name or a date, and changing what they see would be a
    # behaviour change rather than a refactor.
    route = path
    if stage:
        if route == f'/{stage}' or route == f'/{stage}/':
            route = '/'
        elif route.startswith(f'/{stage}/'):
            route = route[len(stage) + 1:]
    print(f'path = {path}, stage = {stage}, root = {root}')
    try:
        ref = event['headers']['referer']
        print(f'referer = {ref}')
    except KeyError:
        pass
    # Handle different header formats
    headers = event.get('headers', {})
    ip = headers.get('X-Forwarded-For') or headers.get('x-forwarded-for', 'Unknown')
    print(f'X-Forwarded-For = {ip}')

    # Cross-site writes (CSRF). A browser resends cached Basic credentials on a
    # form or fetch posted from another site, so the password alone does not
    # stop one. Browsers always send Origin on a cross-origin write; scripts
    # (memspeed upload, pollers) send none, so only a foreign Origin is refused.
    method = ((event.get('requestContext') or {}).get('http') or {}).get('method') \
        or event.get('httpMethod', 'GET')
    origin = headers.get('origin') or headers.get('Origin')
    origin_host = urllib.parse.urlparse(origin or '').hostname or ''
    if method not in ('GET', 'HEAD', 'OPTIONS') and origin is not None and not (
            origin_host.endswith('petergrecian.co.uk') or origin_host == host.split(':')[0]):
        return {'statusCode': 403, 'body': 'Cross-site request refused',
                'headers': {'Content-Type': 'text/plain', 'Cache-Control': 'no-store'}}

    rq = _Request(event=event, context=context, path=path, route=route,
                  stage=stage, host=host, root=root, ip=ip, headers=headers,
                  fav=fav, start_time=start_time)

    handler = _resolve_route(route)
    if handler is None:
        status_code = 404
        html = render_404_page(path)
    else:
        if handler not in _UNLOGGED_ROUTES:
            log_connection(event, context)
        if handler in _PASSWORD_ROUTES and not check_basic_auth(event, GARDENCAM_PASSWORD):
            return {
                'statusCode': 401,
                'body': '<html><body><h1>401 Unauthorized</h1></body></html>',
                'headers': {'Content-Type': 'text/html',
                            'Cache-Control': 'no-store',
                            'WWW-Authenticate': 'Basic realm="petergrecian.co.uk"'},
            }
        result = handler(rq)
        if isinstance(result, dict):     # handler built a complete response
            if handler in _PASSWORD_ROUTES:
                result = {**result, 'headers': {**(result.get('headers') or {}),
                                                'Cache-Control': 'no-store'}}
            return result
        html += result                   # handler returned HTML for the epilogue

    # If html already has complete structure (DOCTYPE), inject favicon into existing <head>
    if html.strip().startswith('<!DOCTYPE') or html.strip().startswith('<html'):
        if fav and '<head>' in html:
            content = html.replace('<head>', f'<head>{fav}', 1)
        else:
            content = html
    else:
        content = f'<html><head>{fav}{html}</body></html>'

    # Log execution metrics
    duration_ms = (time.time() - start_time) * 1000
    headers = event.get('headers', {}) or {}
    ip = headers.get('X-Forwarded-For', headers.get('x-forwarded-for', 'Unknown'))
    user_agent = headers.get('User-Agent', headers.get('user-agent', 'Unknown'))
    log_execution_metrics(context, duration_ms, path, ip, user_agent)

    resp_headers = {'Content-Type': 'text/html; charset=utf-8'}
    if status_code == 404:
        resp_headers['Cache-Control'] = 'public, max-age=300'
    elif handler in _PASSWORD_ROUTES:
        resp_headers['Cache-Control'] = 'no-store'

    return {
        'statusCode': status_code,
        'body': content,
        'headers': resp_headers,
    }

if __name__ == "__main__":
    # mock data
    event = {
        'requestContext': {'stage':'-stage-'},
        'headers': {
            'Host':'-host-',
            'X-Forwarded-For':'-ip-',
            'referer': '-referer'
        },
    }
    class Object(object):
        pass
    context = Object()
    context.log_group_name = '-log_group_name-'
    context.log_stream_name = '-log-stream-name-'
    context.aws_request_id = '-request-id-'
    context.function_name = 'mywebsite-local'
    context.memory_limit_in_mb = 128

    # test all the code
    for p in 'event contents cv anything-else'.split():
        event['path'] = f'/-stage-/{p}'
        print(f'{p:<20}', len(pformat(lambda_handler(event, context))))

