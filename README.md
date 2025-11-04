# duplicity-expire.py

This tool allows deleting old duplicity backups (full and incremental) on a machine where duplicity is not installed, for example a NAS.
The only requirement is Python 3 newer than about 3.5 or so.

I use this with the Task Scheduler on an old Synology NAS to expire the backups I pull from my server using rsync.
This has the advantage that the backups remain secure, even if the server is ever compromised.
However, without duplicity having access to the NAS, old backups are not removed, and the hard drive eventually runs full.
This script solves that by listing all backups and deleting all but the last two full backups and their dependent incremental backups.


## Deletion Logic

The script will delete all full backups above a minimum number, but only those that are older than a given threshold age in days.
All incremental backups that are based on a deleted full backup will also be removed.

Both the minimum age and the minimum number of full backups can be specified on the command line.


## Safeguards

Since deleting backups is a sensitive matter, I tried to put some safeguards and sanity checks in place.
If the script detects anything suspicious, it will terminate instead of blindly deleting your stuff.
The sanity check thresholds can be adjusted at the top of the file.
If you are backing up a very small amount of data, you will probably have to lower these.


## No Warranty

This comes without warranty, as stated in the license.
Inspect the code and run it with `--list` and without `--delete` to see what it would do to your files, before using it for real.
If it deletes all your data or eats your cat, then I am sorry, but you are on your own there. :-(
