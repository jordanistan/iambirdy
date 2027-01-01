#!/usr/bin/env python3
"""Validate the publish artifact: links, fragments, CSP, and preview boundaries."""
from pathlib import Path
from html.parser import HTMLParser
from urllib.parse import urlsplit, unquote
import re, sys, json
import xml.etree.ElementTree as ET

# The photo wall's media host (photos/gallery). Images and videos may load from it; nothing else may.
GALLERY='https://birdy-gallery.birdy-scores.workers.dev'
GALLERY_MEDIA=re.compile(re.escape(GALLERY)+r'/(?:(?:thumbs/)?birdy-[a-f0-9]{16}\.webp|birdy-[a-f0-9]{16}\.mp4)')

class Page(HTMLParser):
    def __init__(self):
        super().__init__(); self.ids=set(); self.refs=[]; self.errors=[]; self.csp=False; self.connect=None; self.img=None; self.media=None; self.scoreboards=set(); self.feeds=set(); self.lang=False; self.h1=0; self.title=False
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if tag=='html': self.lang=a.get('lang')=='en'
        if tag=='h1': self.h1+=1
        if tag=='title': self.title=True
        if a.get('id'):
            if a['id'] in self.ids: self.errors.append('Duplicate element id '+a['id'])
            self.ids.add(a['id'])
        if tag=='meta' and a.get('http-equiv','').lower()=='content-security-policy':
            self.csp=True
            directive=re.search(r'connect-src ([^;]+)',a.get('content',''))
            self.connect=directive.group(1).strip() if directive else None
            directive=re.search(r'img-src ([^;]+)',a.get('content',''))
            self.img=directive.group(1).strip() if directive else None
            directive=re.search(r'media-src ([^;]+)',a.get('content',''))
            self.media=directive.group(1).strip() if directive else None
            if "'unsafe-inline'" in a.get('content','') or "'unsafe-eval'" in a.get('content',''): self.errors.append('Unsafe CSP')
        if a.get('data-scoreboard'): self.scoreboards.add(a['data-scoreboard'])
        if a.get('data-friends-feed'): self.feeds.add(a['data-friends-feed'])
        if any(k.lower().startswith('on') for k in a): self.errors.append('Inline event handler')
        if tag=='script' and not a.get('src'): self.errors.append('Inline script')
        if 'style' in a: self.errors.append('Inline style')
        if tag in ('iframe','object','embed','form'): self.errors.append('Unexpected active embed/form')
        if tag=='input' and a.get('type') in ('password','file'): self.errors.append('Unexpected sensitive input')
        key={'a':'href','link':'href','img':'src','script':'src','video':'src','source':'src'}.get(tag)
        if key and a.get(key): self.refs.append(('canonical' if tag=='link' and a.get('rel')=='canonical' else tag,a[key]))


def check(root):
    root=root.resolve(); errors=[]; pages={}
    for p in root.rglob('*.html'):
        d=Page(); d.feed(p.read_text()); pages[p]=d
        for e in d.errors: errors.append(f'{p.relative_to(root)}: {e}')
        # Network access is limited to the scoreboard API and friends photo feed named on the same page, over HTTPS only.
        origin=lambda u: '{0.scheme}://{0.netloc}'.format(urlsplit(u))
        feeds={origin(u) for u in d.feeds if urlsplit(u).scheme=='https'}
        apis={origin(u) for u in d.scoreboards if urlsplit(u).scheme=='https'}|feeds
        connect=set((d.connect or '').split())
        if not connect or (connect!={"'none'"} and not connect<=apis):
            errors.append(f'{p.relative_to(root)}: connect-src must be none or origins named by the page scoreboard/photo feed')
        # Images come from the artifact itself, the page's own photo feed and the photo wall host.
        if d.img is not None and not set(d.img.split())<={"'self'",GALLERY}|feeds:
            errors.append(f'{p.relative_to(root)}: img-src may add only the page photo feed and gallery origins')
        if d.media is not None and not set(d.media.split())<={"'self'",GALLERY}:
            errors.append(f'{p.relative_to(root)}: media-src may add only the gallery origin')
        if not(d.lang and d.csp and d.h1==1 and d.title): errors.append(f'{p.relative_to(root)}: missing language/CSP/title or invalid H1 count')
    for p,d in pages.items():
        for tag,ref in d.refs:
            u=urlsplit(ref)
            if u.scheme or u.netloc:
                if u.scheme not in ('https','mailto'): errors.append(f'{p.name}: unsafe scheme {u.scheme}')
                if u.scheme=='mailto': errors.append(f'{p.name}: live email address')
                if tag in ('script','img','link','video','source') and not (tag in ('img','video','source') and GALLERY_MEDIA.fullmatch(ref)): errors.append(f'{p.name}: external resource {ref}')
                continue
            target=(root/u.path.lstrip('/')) if u.path.startswith('/') else (p.parent/unquote(u.path) if u.path else p)
            if target.is_dir(): target/='index.html'
            target=target.resolve()
            if not target.is_relative_to(root): errors.append(f'{p.name}: reference leaves artifact'); continue
            if not target.is_file(): errors.append(f'{p.relative_to(root)}: missing {ref}'); continue
            if u.fragment and target.suffix=='.html' and unquote(u.fragment) not in pages[target].ids: errors.append(f'{p.name}: missing fragment {ref}')
    banned={'.env','.git','AGENTS.md','README.md','STATUS.md','sites.json','build.py','check.py','requirements.txt','compose.yaml'}
    for p in root.rglob('*'):
        if p.name in banned or p.name.startswith('.env') or p.is_symlink(): errors.append(f'Internal file/symlink in artifact: {p.relative_to(root)}')
        if not p.is_file(): continue
        if p.suffix=='.js':
            js=p.read_text()
            if re.search(r'\b(eval|localStorage|sessionStorage|XMLHttpRequest|WebSocket|sendBeacon)\b|innerHTML|document\.write|new Function',js): errors.append(f'Unsafe JS sink/network/storage in {p.name}')
        if p.suffix=='.svg':
            try:
                doc=ET.parse(p)
                for item in doc.iter():
                    if item.tag.endswith(('script','foreignObject')) or any(k.startswith('on') for k in item.attrib): errors.append(f'Active SVG in {p.name}')
            except ET.ParseError: errors.append(f'Malformed SVG {p.name}')
        if p.suffix.lower() in {'.jpg','.jpeg','.png','.webp'}:
            data=p.read_bytes()
            markers=(b'Exif\x00\x00',b'<x:xmpmeta',b'http://ns.adobe.com/xap/',b'Photoshop 3.0',b'GPSInfo')
            if any(marker in data for marker in markers):
                errors.append(f'Embedded image metadata in {p.relative_to(root)}')
            if p.suffix.lower()=='.webp' and any(chunk in data for chunk in (b'EXIF',b'XMP ',b'ICCP')):
                errors.append(f'Metadata chunk in {p.relative_to(root)}')
    for e in errors: print(e,file=sys.stderr)
    print(f'Artifact check: {len(pages)} pages, {len(errors)} errors')
    return errors
if __name__=='__main__':
    if len(sys.argv)!=2: raise SystemExit('Usage: check.py <artifact-directory>')
    raise SystemExit(bool(check(Path(sys.argv[1]))))
