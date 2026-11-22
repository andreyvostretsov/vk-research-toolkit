# Data dictionary

## `data/processed/vk_comments_full.csv`

| Column | Type | Meaning |
|---|---|---|
| `comment_id` | int | VK comment id |
| `post_id` | int | VK post id |
| `parent_id` | int / empty | id of the comment this is a reply to |
| `datetime` | string | `dd.mm.yyyy HH:MM:SS +0400`, Asia/Tbilisi |
| `author` | string | pseudonym `vk_user_<from_id>` |
| `group` | string | community name |
| `comment` | string | comment text, whitespace-normalized |
| `likes` | int | likes on the comment |
| `views` | int | views on the parent post |
| `post_text` | string | parent post text |
| `url` | string | direct VK link to the comment |

## `data/processed/vk_comments.csv`

Project pipeline input:

`datetime,author,group,comment`

## Raw layer

`data/raw/vk/<group>/comments.jsonl` — one JSON object per comment, exactly as
returned by the collector; useful for re-processing without another API call.

`data/raw/vk/<group>/posts.json` — group metadata and post count for the run.

## Notes

- VK timestamps are Unix UTC; the collector converts them to Tbilisi time.
- Author names are never stored; only numeric ids wrapped in a pseudonym.
- Deleted comments, comments disabled by the community, and private groups are
  not recoverable through the public API.
