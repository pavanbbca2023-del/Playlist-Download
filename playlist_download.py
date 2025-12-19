import threading
import os
import sys

# Import guards for helpful error messages when dependencies are missing
try:
	import yt_dlp
except Exception:
	yt_dlp = None

try:
	import PySimpleGUI as sg
except Exception:
	sg = None


def _show_import_error(missing):
	msg = (
		'Missing required Python packages: ' + ', '.join(missing)
		+ "\n\nInstall with:\npython -m pip install -r requirements.txt"
	)
	try:
		import tkinter as _tk
		from tkinter import messagebox as _mb
		root = _tk.Tk()
		root.withdraw()
		_mb.showerror('Missing dependencies', msg)
		root.destroy()
	except Exception:
		print(msg, file=sys.stderr)
	sys.exit(1)


GUI_AVAILABLE = True
if yt_dlp is None:
	_show_import_error(['yt-dlp'])

if sg is None:
	GUI_AVAILABLE = False
	msg = 'PySimpleGUI not installed; falling back to console mode.'
	try:
		print(msg, file=sys.stderr)
	except Exception:
		pass


def make_window():
	sg.theme('DarkBlue12')
	layout = [
		[sg.Text('YouTube Playlist URL', size=(15,1)), sg.Input(key='-URL-', expand_x=True), sg.Button('Fetch', key='-FETCH-')],
		[sg.Text('Download Folder', size=(15,1)), sg.Input(key='-FOLDER-', expand_x=True), sg.FolderBrowse()],
		[sg.Text('Format', size=(15,1)), sg.Combo(['mp4', 'mp3'], default_value='mp4', key='-FMT-')],
		[sg.Text('Skip/Select items', size=(15,1)), sg.Input(key='-SKIP-', size=(30,1)), sg.Text('Skip format: comma/ranges, e.g. 1-3,5', text_color='yellow')],
		[sg.Button('Download', bind_return_key=True), sg.Button('Cancel'), sg.Button('Stop', key='-STOP-'), sg.Button('Select All', key='-SELALL-'), sg.Button('Deselect', key='-SELNONE-')],
		[sg.Text('Playlist items (select which to download):')],
		[sg.Text('', key='-STATUS-', size=(60,1))],
		[sg.Listbox(values=[], size=(80,10), key='-ITEMS-', enable_events=True, select_mode=sg.SELECT_MODE_EXTENDED)],
		[sg.ProgressBar(100, orientation='h', size=(50, 20), key='-PROG-',bar_color=('green', 'black'))],
		[sg.Multiline('', key='-LOG-', size=(80,8), disabled=True, autoscroll=True)],
	]
	return sg.Window('YouTube Playlist Downloader', layout, finalize=True)


def download_worker(url, folder, fmt, window, playlist_items=None):
	def progress_hook(d):
		# Send progress dict to main thread
		window.write_event_value('-PROG_EVENT-', d)

	outtmpl = os.path.join(folder, '%(playlist_index)03d - %(title)s.%(ext)s')
	ydl_opts = {
		'outtmpl': outtmpl,
		'progress_hooks': [progress_hook],
		'noplaylist': False,
		'ignoreerrors': True,
		'quiet': True,
		'no_warnings': True,
	}

	# If caller supplied explicit playlist_items string, use it (from selection)
	if playlist_items:
		ydl_opts['playlist_items'] = playlist_items

	if fmt == 'mp3':
		ydl_opts.update({
			'format': 'bestaudio/best',
			'postprocessors': [{
				'key': 'FFmpegExtractAudio',
				'preferredcodec': 'mp3',
				'preferredquality': '192',
			}]
		})

	try:
		with yt_dlp.YoutubeDL(ydl_opts) as ydl:
			ydl.download([url])
		window.write_event_value('-DONE-', 'Download finished')
	except Exception as e:
		window.write_event_value('-DONE-', f'Error: {e}')


def parse_skip(s):
	s = (s or '').strip()
	if not s:
		return set()
	parts = [p.strip() for p in s.split(',') if p.strip()]
	out = set()
	for p in parts:
		if '-' in p:
			try:
				a, b = p.split('-', 1)
				a = int(a); b = int(b)
				out.update(range(a, b+1))
			except Exception:
				continue
		else:
			try:
				out.add(int(p))
			except Exception:
				continue
	return out


def console_download(url, folder, fmt):
	def progress_hook(d):
		status = d.get('status')
		if status == 'downloading':
			downloaded = d.get('downloaded_bytes') or 0
			total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
			if total:
				pct = int(downloaded * 100 / total)
				print(f'\r{pct}% downloaded', end='', flush=True)
		elif status == 'finished':
			print('\nFile finished, processing...')

	outtmpl = os.path.join(folder, '%(playlist_index)03d - %(title)s.%(ext)s')
	ydl_opts = {
		'outtmpl': outtmpl,
		'progress_hooks': [progress_hook],
		'noplaylist': False,
		'ignoreerrors': True,
		'quiet': True,
		'no_warnings': True,
	}
	if fmt == 'mp3':
		ydl_opts.update({
			'format': 'bestaudio/best',
			'postprocessors': [{
				'key': 'FFmpegExtractAudio',
				'preferredcodec': 'mp3',
				'preferredquality': '192',
			}]
		})

	try:
		with yt_dlp.YoutubeDL(ydl_opts) as ydl:
			ydl.download([url])
		print('\nDownload finished')
	except Exception as e:
		print('\nError:', e, file=sys.stderr)


def console_main():
	print('YouTube Playlist Downloader (console mode)')
	url = input('Playlist URL: ').strip()
	if not url:
		print('No URL entered; exiting.')
		return
	folder = input('Download folder (leave blank for current): ').strip() or os.getcwd()
	fmt = input('Format (mp4/mp3) [mp4]: ').strip() or 'mp4'
	os.makedirs(folder, exist_ok=True)
	console_download(url, folder, fmt)


def main():
	window = make_window()
	download_thread = None
	state = {'_skip_val': '', '_entries': [], '_status_map': {}, '_total': 0}

	while True:
		event, values = window.read()
		if event == sg.WIN_CLOSED or event == 'Cancel':
			break

		if event == '-FETCH-':
			# fetch playlist info and populate listbox
			url = values['-URL-'].strip()
			if not url:
				window.write_event_value('-LOGMSG-', 'Enter a playlist URL to fetch')
				continue
			window.write_event_value('-LOGMSG-', 'Fetching playlist info...')
			try:
				with yt_dlp.YoutubeDL({'quiet': True}) as ydl_info:
					info = ydl_info.extract_info(url, download=False)
				entries = info.get('entries') or []
				items = []
				state['_entries'] = []
				idx = 1
				for e in entries:
					if not e:
						continue
					title = e.get('title') or e.get('id') or 'untitled'
					state['_entries'].append(title)
					state['_status_map'][idx] = 'pending'
					items.append(f"{idx} - {title} [pending]")
					idx += 1
				state['_total'] = idx - 1
				window['-ITEMS-'].update(values=items)
				window.write_event_value('-LOGMSG-', f'Fetched {state["_total"]} items')
			except Exception as e:
				window.write_event_value('-LOGMSG-', f'Failed to fetch playlist: {e}')

		if event == '-SELALL-':
			n = len(state['_entries'])
			if n:
				window['-ITEMS-'].update(set_to_index=list(range(n)))
			continue

		if event == '-SELNONE-':
			window['-ITEMS-'].update(set_to_index=[])
			continue

		if event == 'Download':
			url = values['-URL-'].strip()
			folder = values['-FOLDER-'] or os.getcwd()
			fmt = values['-FMT-']
			if not url:
				window['-STATUS-'].update('Enter a playlist URL')
				continue
			os.makedirs(folder, exist_ok=True)
			window['-STATUS-'].update('Starting download...')
			window['-PROG-'].update(0)
			# build playlist_items from selection or skip input
			selected = values.get('-ITEMS-') or []
			playlist_items = None
			if selected:
				# parse selected strings like '1 - title [status]'
				indices = []
				for s in selected:
					try:
						i = int(s.split('-',1)[0].strip())
						indices.append(i)
					except Exception:
						continue
				indices.sort()
				# compress into ranges
				ranges = []
				start = prev = None
				for num in indices:
					if start is None:
						start = prev = num
					elif num == prev + 1:
						prev = num
					else:
						if start == prev:
							ranges.append(str(start))
						else:
							ranges.append(f"{start}-{prev}")
						start = prev = num
				if start is not None:
					if start == prev:
						ranges.append(str(start))
					else:
						ranges.append(f"{start}-{prev}")
				playlist_items = ','.join(ranges)
			else:
				sk = values.get('-SKIP-', '').strip()
				if sk and state.get('_total', 0) > 0:
					sk_set = parse_skip(sk)
					include = [str(i) for i in range(1, state['_total']+1) if i not in sk_set]
					if include:
						# compress
						ranges = []
						start = prev = None
						for num in map(int, include):
							if start is None:
								start = prev = num
							elif num == prev + 1:
								prev = num
							else:
								if start == prev:
									ranges.append(str(start))
								else:
									ranges.append(f"{start}-{prev}")
								start = prev = num
						if start is not None:
							if start == prev:
								ranges.append(str(start))
							else:
								ranges.append(f"{start}-{prev}")
						playlist_items = ','.join(ranges)
			window.write_event_value('-LOGMSG-', f'Starting download: {url} items={playlist_items or "all"}')
			download_thread = threading.Thread(target=download_worker, args=(url, folder, fmt, window, playlist_items), daemon=True)
			download_thread.start()

		if event == '-LOGMSG-':
			msg = values[event]
			old = window['-LOG-'].get()
			window['-LOG-'].update((old + '\n' + msg).lstrip('\n'))

		if event == '-PROG_EVENT-':
			d = values[event]
			status = d.get('status')
			# update per-item status if playlist_index present
			pidx = d.get('playlist_index')
			if pidx and state.get('_entries'):
				try:
					pi = int(pidx)
					existing = state['_status_map']
					existing[pi] = status
					# rebuild display list preserving selection
					display = []
					for i, title in enumerate(state['_entries'], start=1):
						st = existing.get(i, 'pending')
						display.append(f"{i} - {title} [{st}]")
					selected = window['-ITEMS-'].get()
					window['-ITEMS-'].update(values=display)
					# try to restore selection by matching indices
					if selected:
						sel_idx = []
						for s in selected:
							try:
								si = int(s.split('-',1)[0].strip())
								sel_idx.append(si-1)
							except Exception:
								pass
						window['-ITEMS-'].update(set_to_index=sel_idx)
				except Exception:
					pass
			if status == 'downloading':
				downloaded = d.get('downloaded_bytes') or 0
				total = d.get('total_bytes') or d.get('total_bytes_estimate') or 0
				if total:
					pct = int(downloaded * 100 / total)
					window['-PROG-'].update(pct)
					filename = d.get('filename') or d.get('tmpfilename') or ''
					window['-STATUS-'].update(f'Downloading: {os.path.basename(filename)} {pct}%')
				else:
					window['-STATUS-'].update('Downloading...')

			elif status == 'finished':
				window['-PROG-'].update(100)
				window['-STATUS-'].update('File finished, processing...')

		if event == '-DONE-':
			window['-STATUS-'].update(values[event])
			window.write_event_value('-LOGMSG-', values[event])

		if event == '-STOP-':
			window['-STATUS-'].update('Stop requested — will stop after current file (if possible)')
			window.write_event_value('-LOGMSG-', 'Stop requested by user')

	window.close()


if __name__ == '__main__':
	try:
		if GUI_AVAILABLE:
			main()
		else:
			console_main()
	except Exception as exc:
		if GUI_AVAILABLE:
			sg.popup_error('Fatal error', str(exc))
		else:
			print('Fatal error:', exc, file=sys.stderr)
		raise
