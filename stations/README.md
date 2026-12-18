# Station timetable

The timetable branch serves a short XMLTV schedule of program titles and UTC times. It contains no streams or playlist files. Station IDs are matching keys. Name and region matches can be imperfect. This separate feed does not certify broadcast identity or modify the verified supplement.

Timing sources include EPGShare country listings and Ferteque's epg41, with sports fixtures from NHL and ESPN. Dates, regional schedules and game lengths can change. Station rows include plain-text episode names and descriptions when available. The description includes the episode name for clients that hide subtitles. Sports-only runs retain these fields. Images and links are omitted. A fresh build runs every six hours. The intermediate three-hour job checks matchups against published slots. Failed checks leave the last timetable in place.

Numbered event keys share this same timetable. Match exact numeric IDs across dummy and event prefixes. Accept supported team sports only when both sides and the date match the fixture schedule. NFL weekday tags allow a correction to the adjacent day. Game end times use scheduled slots. Numbered slots require their own source assignment; historical NBA bank offsets are no longer used to infer mirrors. Even direct source listings carry the prefix `Unverified feed` because a matching fixture and EPG ID do not prove that a provider stream is available or showing that game. If event data is unavailable, stale or incomplete, the station refresh still proceeds and numbered slots display `No confirmed event`. No confirmed event means no trusted slot assignment, not proof the stream is offline. These status rows never count toward regular station coverage.


### Catalogue and matchup maintenance

The normal refresh cadence is unchanged. For generic live NBA, NHL and NFL broadcasts, the programme text must identify both teams in a single fixture starting within 30 minutes of the listing. A national schedule alone cannot identify an affiliate feed.

The private catalogue checker produces catalog_slots.json from four matching playlists and a provider export. The public file contains only an upload timestamp, standard event labels and NFL team nicknames. Never commit raw playlists, provider exports, source URLs or the private report. When a numbered team-sport slot is missing in the catalogue, suppress its matchup. The previous NFL exception for December 14 was removed. Only matching Game Pass numbers and unambiguous team pairs are accepted. The mapping expires after 72 hours and requires a current fixture. NFL Event 14 retains the dedicated RedZone schedule. NFL windows are estimated at four hours and expire on a final status. Provider metadata alone does not establish playback.
