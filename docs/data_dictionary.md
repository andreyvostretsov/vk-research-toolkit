# Data dictionary

Paths below are relative to a project directory, for example
`projects/migration_georgia/`.

## `data/processed/vk_comments_full.csv`

| Column | Type | Meaning |
|---|---|---|
| `comment_id` | int | VK comment id |
| `post_id` | int | VK post id |
| `parent_id` | int / empty | id of the comment this is a reply to |
| `datetime` | string | `dd.mm.yyyy HH:MM:SS +0400`, project timezone |
| `author` | string | pseudonym `vk_user_<from_id>` |
| `group` | string | community name |
| `comment` | string | comment text, whitespace-normalized |
| `likes` | int | likes on the comment |
| `views` | int | views on the parent post |
| `post_text` | string | parent post text |
| `url` | string | direct VK link to the comment |

## `data/processed/vk_comments.csv`

Pipeline input:

`datetime,author,group,comment`

## `data/output/documents_enriched.csv`

One row per document (message or aggregation window):

| Column | Type | Meaning |
|---|---|---|
| `doc_id` | string | `msg_...` or `doc_...` |
| `group` | string | community |
| `source` | string | source, currently `vk` |
| `window_start`, `window_end` | datetime | window bounds; equal in `message` mode |
| `period` | string | month `YYYY-MM` |
| `text` | string | document text |
| `message_count` | int | how many messages were aggregated |
| `lang_distribution` | JSON string | language shares |
| `topic_id` | int | KMeans cluster id |
| `sentiment` | string | `positive` / `negative` / `neutral` |
| `label_<name>` | string | label from `labels.yaml`, e.g. `label_driver` |
| `entities` | list | entities found with `gazetteer.yaml` |
| `author_hash` | string | only in `message` mode |

## Analytical tables

- `topic_distribution.csv` — `topic_id,count,share`;
- `temporal_dynamics.csv` — `period,topic_id,count,share`;
- `group_comparison.csv` — `group,topic_id,count,share`;
- `label_<name>_distribution.csv` — `label,count,share`;
- `label_<name>_temporal.csv` — `period,label,count,share`;
- `label_<name>_by_group.csv` — `group,label,count,share`;
- `entity_frequency.csv` — `entity,type,parent,count,share`;
- `entity_by_group.csv` — `entity,type,parent,group,count,share`;
- `entity_sentiment.csv` — `entity,type,parent,sentiment,count,share`;
- `entity_topics.csv` — `entity,type,parent,topic_id,count,share`.

`texts_by_entity/<entity>.csv` contains random text samples for one entity.

## Raw layer

`data/raw/vk/<group>/comments.jsonl` — one JSON object per comment, exactly as
returned by the collector; useful for re-processing without another API call.

`data/raw/vk/<group>/posts.json` — group metadata and post count for the run.

## Notes

- VK timestamps are Unix UTC; the collector converts them to the project
  timezone (Asia/Tbilisi for the migration profile).
- Author names are never stored; only numeric ids wrapped in a pseudonym.
- Deleted comments, comments disabled by the community, and private groups are
  not recoverable through the public API.
- Labels and entities are keyword-based; they are screening features, not
  ground truth.
