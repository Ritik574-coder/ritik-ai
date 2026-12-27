# Calendar and reminders

## Schedule a project

From **Tasks & Kanban**, filter by project or phase and open **Gantt**. Choose one, two or four weeks. The arrows move a page at a time. Pick a date for a custom starting day or use **Today**. The left column stays in place when scrolling across dates. A dated task beyond the visible range has an arrow to bring it into view. **Set dates** schedules a task that has neither date.

![Gantt view of six sample warehouse tasks](verification/gantt.png)

- Select the task name to edit the full record. Select a bar, its link count or a time in [Timeline](verification/timeline.png) to open the [schedule editor](verification/schedule-editor.png). All these controls work from the keyboard. On a [narrow screen](verification/gantt-phone.png), scroll across the grid or use Timeline for the complete titles and times.
- Drag the middle of a bar to shift both dates by calendar days. Drag the left or right edge to adjust a start or deadline. A diamond marks a milestone. The bar covers each local date touched, including the due date. Review the precise times before saving. Cancel discards the proposed edit.
- To add a dependency, search for another task from the same project and select it. Select a linked name to remove it. **Save schedule** commits the dates and links in one revision. A cycle or stale revision stops the save. Completed tasks require finished dependencies.
- A red dashed line marks a dependency whose unfinished predecessor is due after the next task starts. The editor also warns about affected following tasks. Warnings leave you in control of overlapping work. No other task moves automatically. Only links with both endpoints visible on this page are drawn. The link count includes dependencies outside the current filter or date window.
- Timeline sorts starts and deadlines across the filtered set before paging. A task spanning two dates contributes two entries. A same-day task appears once with its time range. Undated work follows dated work. Pages contain up to 80 timeline entries or 80 Gantt rows.

Use the **Calendar** tab to open the 30-day agenda at the displayed range. Drag either date of a task to shift its schedule, preserving the local time. Calendar displays the boundaries of multi-day work and shows a same-day pair as a time block. A task without a deadline can appear on its start day. Its start does not create a deadline notification. The separate **Find free time** action treats a task's full start-to-deadline interval as busy when searching for an opening.

## Plan a day

Choose a project in Calendar or keep all projects visible. Select a date to start a block with your workspace hours. **Morning routine** and **Evening routine** open daily drafts for the first or last 30 minutes of those hours. Shorter working windows use their full length. Review the date, title and repeat rule, then choose **Save**. Cancel leaves the calendar unchanged.

For a holiday on 8 March, choose **All day**, start on 8 March and set the end to 9 March. The end is the first day after the event. These dates follow a change to the workspace time zone. A timed meeting keeps its instant, and its recurrence uses its original zone until you change the times. Studio initially uses Asia/Kolkata. Change the zone or work hours in My Workspace.

## Repeat or move a meeting

- Select daily, weekly or monthly, then an interval between 1 and 365. For every other week enter 2.
- Leave both end fields blank for an ongoing series. Otherwise enter a last date, inclusive, or a count of up to 5,000 occurrences. The calendar accepts dates from 1970 through 2099.
- For late-month meetings choose the month's last available day or skip months missing that day. Nonexistent local start times during a daylight saving change are skipped. Ambiguous local input uses the earlier offset. A timed event keeps its elapsed length. All-day events keep their number of calendar days.
- Enter up to 366 comma-separated dates to skip. A skipped date consumes a place in a counted series. A nonexistent time or invalid day does not.
- Drag one occurrence to another day and confirm. Studio adds an exception and creates an independent event with its own identifier. Later edits to the series leave the detached event alone. Opening the repeating event editor changes the full series. Review overlaps marked in the calendar.
- Completing a recurring **task** creates its next open task. This is a separate operation from expanding an event.

## Exchange a calendar

**Export events** covers active events in the selected project or all visible projects when no project is selected. The file includes titles, notes, location and reminders. Review it before sharing. **Import ICS** uses the current project. Matching identifiers anywhere in that workspace are skipped. An import does not update a prior copy. An unsupported event rolls back the whole import. Use up to 500 events and 1,000,000 UTF-8 bytes per file.

Studio implements a subset of [iCalendar](https://www.rfc-editor.org/rfc/rfc5545.html). It accepts date-only events, timed events with explicit ends, UTC, floating local times and installed IANA zones. A date without an end defaults to one day. It reads simple daily, weekly and monthly rules with intervals, limits and excluded dates. A single matching weekday is accepted for a weekly rule. It supports one display alarm expressed in minutes, hours or days before the start. Descriptions and locations use escaped text. Export folds long lines at 75 UTF-8 bytes.

Yearly or complex multi-day rules, detached RECURRENCE-ID overrides, RDATE, duration-based ends, repeated alarms and mail alarms are unsupported. Studio ignores attachments, attendees and custom zone definitions. It exports IANA names for repeating timed meetings without embedding VTIMEZONE. Check compatibility before relying on a different calendar client. A moved occurrence exports as an exclusion and separate event. Google import is a separately authorized, one-time read of the next 30 days.

## Delivery and recovery

A lead of zero schedules a local inbox reminder for the start. The maximum lead is 43,200 minutes. The server and optional [worker](../DEPLOYMENT.md) check every 15 seconds. Closing a tab is safe while one process is running. When both are stopped, reminders wait until restart. A missed series produces one catch-up notification and advances to the next future reminder. Opening Notifications shows the stored messages. Studio does not send email or operating-system alerts.

Use the same release for the worker and interactive server. An older worker cannot advance the new event queue. Finish and save any drafts in older windows before switching. A serialized write transaction records the notification, workflow actions and next time together. Updating titles or exclusions preserves processed deadlines.
