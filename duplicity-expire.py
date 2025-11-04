#!/usr/bin/env python3

import sys
import os
from datetime import datetime, timedelta
import time
import argparse

# Some sanity checks. See usage in code below.
MIN_KEEP_FILES_FULL = 100
MIN_KEEP_FILES_INC = 10
MIN_KEEP_FRACTION = 0.8

parser = argparse.ArgumentParser(
                    prog='duplicity-expire.py',
                    description='Expire / prune / delete old duplicity backups',
                    epilog='More info: https://github.com/fritzw/duplicity-expire')
parser.add_argument('target_directory')
parser.add_argument('--verbose', '-v', action='store_true',
        help='Print some diagnostic messages')
parser.add_argument('--delete', action='store_true',
        help='Actually delete files instead of just listing them')
parser.add_argument('--force', action='store_true',
        help='Ignore failing sanity checks and continue anyway (does not imply --delete)')
parser.add_argument('--list', '-l', action='store_true',
        help='List files to be deleted for diagnostic purposes')
parser.add_argument('--retain', default=2, type=int,
        help='Minimum number of full backups to keep')
parser.add_argument('--min-age',default=65, type=int,
        help='Minimum age of full backups, in days, before they are considered for deletion')
args = parser.parse_args()



def parse_datetime(s):
    return datetime.strptime(s, '%Y%m%dT%H%M%SZ')

def verbose_print(*print_args, **kwargs):
    if args.verbose: print(*print_args, **kwargs)

## Start by listing all files in target directory
path = args.target_directory
files = sorted(os.listdir(path))
files = [ f for f in files if f[-4:] == '.gpg' ]

files_full = [ f for f in files if '-full' in f ]
files_inc = [ f for f in files if '-inc' in f or '-new-signatures' in f ]
files_all = set(files_full + files_inc)
files_other = [ f for f in files if f not in files_all ]
# print('Total:', len(files))
# print('All:  ', len(files_all))
# print('Full: ', len(files_full))
# print('Inc:  ', len(files_inc))
# print('Other:', len(files_other))
# print('Sum:  ', len(files_full) + len(files_inc) + len(files_other))
if len(files_other) > 0:
    print("Error: Unexpected files encountered in duplicity folder:", file=sys.stderr)
    print(files_other[:4] + (['...'] if len(files_other) > 4 else []), file=sys.stderr)
    print("Remove these files and try again", file=sys.stderr)
    sys.exit(1)

full_backup_file_times = [ parse_datetime(f.split('.')[1]) for f in files_full ]
inc_backup_file_times = [ parse_datetime(f.split('.')[3]) for f in files_inc ]
# remove duplicates datetimes from file list
full_backups = list(reversed(sorted(set(full_backup_file_times))))
inc_backups = list(reversed(sorted(set(inc_backup_file_times))))

## Deduce which incremental backups belong to which full backup

now = datetime.fromtimestamp(time.time())
time_bounds = [now] + full_backups
min_age = timedelta(days=args.min_age)
full_backup_incrementals = {
    time_full: [t for t in inc_backups if time_full < t < time_bounds[i] ]
    for i, time_full in enumerate(full_backups)
}

# Sometimes the download process is interrupted during the first try.
# Only count full backups which have at least one incremental backup,
# so that backups that might not yet be downloaded completely are not
# considered for the minimum number of full backups to keep.
complete_full_backups = list(reversed(sorted(
    time for time,incs in full_backup_incrementals.items() 
    if len(incs) > 0
)))
mature_full_backups = list(reversed(sorted(
    time for time in complete_full_backups
    if now - time > min_age
)))


## List all the backups and files that would be deleted
to_delete_full = {
    time for i,time in enumerate(complete_full_backups)
    if i >= args.retain and now - time > min_age
}
to_delete_inc = set(
    time for time_full in to_delete_full
    for time in full_backup_incrementals[time_full]
)
files_to_delete_full = [
    files_full[i] for i,time in enumerate(full_backup_file_times)
    if time in to_delete_full
]
files_to_delete_inc = [
    files_inc[i] for i,time in enumerate(inc_backup_file_times)
    if time in to_delete_inc
]
to_keep_full = {
    time for i,time in enumerate(complete_full_backups)
    if i < args.retain or now - time <= min_age
}
to_keep_inc = set(
    time for time_full in to_keep_full
    for time in full_backup_incrementals[time_full]
)
files_to_keep_full = [
    files_full[i] for i,time in enumerate(full_backup_file_times)
    if time in to_keep_full
]
files_to_keep_inc = [
    files_inc[i] for i,time in enumerate(inc_backup_file_times)
    if time in to_keep_inc
]

assert set(files_to_keep_full).isdisjoint(set(files_to_delete_full)), 'BUG: No file can be in both KEEP and DELETE lists'
assert set(files_to_keep_inc).isdisjoint(set(files_to_delete_inc)), 'BUG: No file can be in both KEEP and DELETE lists'
assert set(files_to_keep_inc) | set(files_to_delete_inc) | set(files_to_keep_full) | set(files_to_delete_full) == set(files), 'BUG: KEEP and DELETE must account for all files'


if args.verbose:
    print(f'There are currently {len(complete_full_backups)} out of {args.retain} complete full backups.')
    if len(complete_full_backups) > args.retain:
        print('{} of these are not considered for deletion because they are too new'.format(
            len(complete_full_backups) - len(mature_full_backups)))
    for i, time in enumerate(full_backups):
        incs = full_backup_incrementals[time]
        print('{} [{} incrementals, {} days old] ({})'.format(
            time, len(incs), (now - time).days,
            "remove" if time in to_delete_full else
            "keep" if time in mature_full_backups else
            "keep, too new"))

if len(to_delete_full) == 0:
    verbose_print(f'Nothing to do.')
    sys.exit(0) # Nothing to do, exit quietly

# If we arrive here that means that some backups have to be deleted

## Do some accounting for sanity checks and reporting
keep_bytes_full = sum(os.path.getsize(os.path.join(path, f)) for f in files_to_keep_full)
keep_bytes_inc = sum(os.path.getsize(os.path.join(path, f)) for f in files_to_keep_inc)
keep_bytes_total = keep_bytes_full + keep_bytes_inc
delete_bytes_full = sum(os.path.getsize(os.path.join(path, f)) for f in files_to_delete_full)
delete_bytes_inc = sum(os.path.getsize(os.path.join(path, f)) for f in files_to_delete_inc)
delete_bytes_total = delete_bytes_full + delete_bytes_inc

verbose_print('Will KEEP {} complete full backups ({} files, {:.1f} GiB)'.format(
    len(to_keep_full), len(files_to_keep_full),
    keep_bytes_full/1024**3))
verbose_print('Will KEEP {} incremental backups ({} files, {:.1f} GiB)'.format(
    len(to_keep_inc), len(files_to_keep_inc),
    keep_bytes_inc/1024**3))

verbose_print('Will DELETE {} full backups ({} files, {:.1f} GiB)'.format(
    len(to_delete_full), len(files_to_delete_full),
    delete_bytes_full/1024**3))
verbose_print('Will DELETE {} incremental backups ({} files, {:.1f} GiB)'.format(
    len(to_delete_inc), len(files_to_delete_inc),
    delete_bytes_inc/1024**3))

## Sanity Checks to make sure we are not deleting unreasonable amounts of data
sane = True
def sanity_check(test_successful, message):
    if not test_successful:
        print('ERROR: ' + message, file=sys.stderr)
        global sane # insane use of global variables
        sane = False

# These thresholds can be adjusted at the top of the file
# for the amount of data you expect to be in your backups.
sanity_check(delete_bytes_full < MIN_KEEP_FRACTION * keep_bytes_full,
    'Deleted backups should not be much larger than remaining data')
sanity_check(len(files_to_keep_full) > MIN_KEEP_FILES_FULL * args.retain,
    'Should keep a minimum of {} full backup files'.format(MIN_KEEP_FILES_FULL * args.retain))
sanity_check(len(files_to_keep_inc) > MIN_KEEP_FILES_INC * args.retain,
    'Should keep a minimum of {} incremental backup files'.format(MIN_KEEP_FILES_INC * args.retain))

if not sane:
    print('WARNING: Sanity checks failed. Proceed with caution.', file=sys.stderr)
    if not args.force:
        sys.exit(1)


## Actually delete the listed files (if --delete was given)
if args.list:
    if args.delete:
        print('Deleting the following files:')
    else:
        print('Would delete the following files:')
for f in files_to_delete_full + files_to_delete_inc:
    if args.list: print(f)
    if args.delete: os.remove(os.path.join(path,f))

if args.delete:
    verbose_print('Done.')
else:
    print('Preview mode. Did not delete any files.')
    print('Run again with --delete in order to actually delete these files')

# Return nonzero exit code so that the Synology Task Scheduler sends an e-mail
#sys.exit(5)
