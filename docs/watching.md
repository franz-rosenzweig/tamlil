<sub>[Tamlil docs](README.md) › Using it</sub>

# Watching

Clicking a moment, in the search results or in a chat answer, opens the video at that line, with its whole transcript under it, scrolled to that line and marked.

![A lecture open at 1:04](images/video.png)
*The player at the moment, a tick for each of the 11 matches, and the transcript.*

- **The player** is a private Invidious that runs next to Tamlil, so the video plays without YouTube's page around it and starts at the moment.
- **The ticks** under the player are every match in this video. Click one to jump there. The one you're on is yellow.
- **← →** go to the previous or the next match.
- **YouTube ↗** opens the same moment on YouTube.
- **Ask** opens a chat with Claude about this video (see [Chat](chat.md)).
- **← and the search**, above the player, go back to the results.

Next to the player are the channel, the date, the length, the language, where the text came from (with ivrit.ai when it's Hebrew Whisper), and how many lines matched.

## The transcript

Every line has its time, and clicking the time jumps the player there. The lines that matched are tinted and carry their label (**Exact**, **Form** or **Spelling**, see [Searching](searching.md)), and the line the player is on has a mark at its side.

**Find** looks for any text in this one transcript as you type, ignoring niqqud, and highlights it. The count next to it says how many lines have it.

**Pin video** keeps the video in view while you read and scroll the transcript. On a wide screen the transcript moves beside the video, and on a phone the video stays at the top with the lines scrolling under it. Click it again to put things back. Tamlil remembers the choice on each device.

## Sharing and exporting

**Share** makes a link to this video's transcript that anyone can open, even without an account. It opens a plain page with the video (from YouTube itself), the whole transcript and Find. With **At 1:04** ticked, the link starts at the moment you're on, and that line is marked. **Copy** copies it, **Send…** (on a phone) opens the phone's own share sheet, and **Copy YouTube link** copies YouTube's link at the same moment.

![Share open on a lecture: the link, At 1:04, and Copy YouTube link](images/share.png)

There's one link per video, so sharing it again gives the same link with a new time. Every shared link is listed in Settings under **Shared links**, where **✕** stops it working. People see the links they made, and the owner sees all of them.

**Export** downloads the transcript:

- **Text:** the title, the channel, the date and the YouTube link, then every line with its time, like `[12:48] …`.
- **Subtitles:** `.srt` or `.vtt`, for a video player or a subtitle editor.
- **JSON:** every line with its start and end in milliseconds, for anything else.

A whole channel can be exported from the Library too (see [The Library](the-library.md#exporting-a-source)).

## Redo

**Redo** has the video transcribed again with Whisper, in **עברית** (with ivrit.ai's Hebrew model) or **English**, even when it already has captions. It's for a video whose captions are poor, or one that was transcribed in the wrong language. The old transcript stays searchable until the new one is ready, and **Queued** shows next to **Text** until then. A redo goes ahead of the videos waiting in line, and takes about half an hour for an hour of Hebrew.

<sub>Next: [Chat](chat.md)</sub>
