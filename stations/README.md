# Station timetable

The timetable branch serves a short XMLTV schedule of program titles and UTC times. It contains no streams or playlist files. Station IDs are matching keys. Name and region matches can be imperfect. This separate feed does not certify broadcast identity or modify the verified supplement.

Timing sources include EPGShare country listings and Ferteque's epg41, with sports fixtures from NHL and ESPN. Dates, regional schedules and game lengths can change. The build omits descriptions, images, episode text and links. A fresh build runs every six hours. The intermediate three-hour job checks matchups against published slots. Failed checks leave the last timetable in place.
