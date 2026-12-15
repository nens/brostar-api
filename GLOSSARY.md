# BROSTAR API

Imports and delivers BRO (Basisregistratie Ondergrond) data on behalf of data owners.

## Language

**Import**:
The retrieval of BRO objects for one data owner, KVK number and BRO domain, stored in the local database.
_Avoid_: Sync, harvest

**ImportTask**:
The record of one bulk Import, including its status, progress and current ID.
_Avoid_: Bulk job

**BRO-ID**:
The identifier of a single BRO object, such as a GLD or GMW. BRO-IDs of an ImportTask are processed in ascending order.
_Avoid_: Object ID

**Current ID**:
The BRO-ID an ImportTask is working on, or will resume with after a restart. Every BRO-ID before it has been handled.
_Avoid_: Cursor, checkpoint

**Import chain**:
The strictly sequential processing of one ImportTask's BRO-IDs, one after the other. Chains of different BRO domains run in parallel.
_Avoid_: Batch, window

**Stalled ImportTask**:
An ImportTask that is still PROCESSING but has not been updated for 15 minutes, typically after a server restart. It is resumed from its current ID.
_Avoid_: Hung, stuck
