Current features:
- Pause, unpause
- Skip forward or return 1 song
- Random skip
- Shuffle
- Display queue
- Play specific song
- Added a search function for queries for playlists or songs so they do not have to be exact
- Playlists
- Song Downloader
- Album search, ordered downloads, and retrying incomplete albums

———————————————————————————————————————————————————————————————————————————————————————————
Future features:

- Chrome extension to analyse Youtube Music song choices

- Playlists 2.0 
    - GUI will be implemented to create playlists and offer playlist management services
    - Features to be added: Create, Clone, Archive and Delete

- Smart song playing system:
    - Weighted skips
        - Store information on skips (including shuffles, searches) and fully listened to.
    - Introduction of dynamic queuing 
    - Remember last song listened to
    - Remember last playlist listened to (playlist return command)

- Lyrics 3.0
    - Sync lyrics to music (more difficult, but we will see), alternatively allow the user to manually trigger the next line
    - Improve the formatting of the lyrics
    - Allow users to directly add or edit lyrics for any song

- Smart Storage
    - Delete or zip songs that have not been listened to in a while
    - Allow user to set storage cap
    - Redundant? Is storage really an issue?

- Discord bot implementation

- Mobile app with phone-to-terminal syncing
    - Sync the song catalogue and audio files between the Flutter app and Python terminal player
    - Sync listening history in both directions without duplicating playback events
    - Use stable song identities and audio content hashes so device-specific file paths are not treated as song identity
    - Choose and document a sync transport and conflict policy before implementing sync; no cloud service is assumed
    - QR-code based song sharing (for fun)

- Quality of Life and other improvements:
    - Delete songs
    - Ability to speed up/ slow down songs
    - Download playlists
    - Auto-select current playlist
    - Improved search 
    - Have the audit log also capture the output
    - Auto-pause upon output device change (eg. headphones disconnect)
    - Play again x times
    - Play all songs by an artist
    - Like and dislike songs
    - 

- Recap/stats

- Headphone/Earbud commands
    - Previous/Next
    - Safe hearing (something like what Apple has)

Bugs:
- Not really a bug but the search service is imprecise at times, should find a replacement similar to the 'z' used in terminal.
- Sometimes for songs with extensive names with parantheses (tell me im okay patrick) the name of the song is saved (slightly) differently than the file name in the database.
- Index based search is a bit finnicky
- The mechanism obtaining the song name and artist from the file name often leaves underscores.
- Song name and artist are not always accurate (expected)

