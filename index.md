---
layout: default
title: Posts
---
# Posts

{% for post in site.posts %}
- [{{ post.title }}]({{ post.url | relative_url }}) ({{ post.date | date: "%B %-d, %Y" }})<br>{{ post.description }}
{% endfor %}
