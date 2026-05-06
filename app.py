import os, sqlite3, uuid
from datetime import datetime
from functools import wraps
from flask import Flask, render_template, request, redirect, url_for, session, jsonify, send_from_directory
from flask_socketio import SocketIO, emit, join_room, leave_room
from werkzeug.security import generate_password_hash, check_password_hash
from werkzeug.utils import secure_filename

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(BASE_DIR, 'chat.db')
UPLOAD_DIR = os.path.join(BASE_DIR, 'static', 'uploads')
AVATAR_DIR = os.path.join(UPLOAD_DIR, 'avatars')
FILE_DIR = os.path.join(UPLOAD_DIR, 'files')
os.makedirs(AVATAR_DIR, exist_ok=True); os.makedirs(FILE_DIR, exist_ok=True)

app = Flask(__name__)
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY','zalo-flask-pro-secret')
app.config['MAX_CONTENT_LENGTH'] = 25 * 1024 * 1024
socketio = SocketIO(app, cors_allowed_origins='*', async_mode='threading')

online_users = {}  # user_id -> {sid,name}
sid_users = {}     # sid -> user_id

def now(): return datetime.now().strftime('%d/%m/%Y %H:%M')
def iso(): return datetime.now().isoformat(timespec='seconds')

def db():
    conn = sqlite3.connect(DB)
    conn.row_factory = sqlite3.Row
    return conn

def init_db():
    con = db(); cur = con.cursor()
    cur.executescript('''
    CREATE TABLE IF NOT EXISTS users(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      username TEXT UNIQUE NOT NULL,
      password TEXT NOT NULL,
      role TEXT DEFAULT 'user',
      avatar TEXT DEFAULT '/static/img/default-avatar.svg',
      bio TEXT DEFAULT '',
      is_active INTEGER DEFAULT 1,
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS rooms(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      name TEXT NOT NULL,
      type TEXT NOT NULL DEFAULT 'group',
      owner_id INTEGER NOT NULL,
      background TEXT DEFAULT '#dff4ff',
      created_at TEXT NOT NULL
    );
    CREATE TABLE IF NOT EXISTS room_members(
      room_id INTEGER NOT NULL,
      user_id INTEGER NOT NULL,
      PRIMARY KEY(room_id,user_id)
    );
    CREATE TABLE IF NOT EXISTS messages(
      id INTEGER PRIMARY KEY AUTOINCREMENT,
      sender_id INTEGER NOT NULL,
      receiver_id INTEGER,
      room_id INTEGER,
      content TEXT DEFAULT '',
      msg_type TEXT DEFAULT 'text',
      file_url TEXT,
      file_name TEXT,
      created_at TEXT NOT NULL
    );
    ''')
    for name, username, pw, role in [('Admin','admin','123456','admin'),('Nguyễn Văn An','user1','123456','user'),('Trần Thị Bình','user2','123456','user')]:
        if not cur.execute('SELECT id FROM users WHERE username=?',(username,)).fetchone():
            cur.execute('INSERT INTO users(name,username,password,role,created_at) VALUES(?,?,?,?,?)',(name,username,generate_password_hash(pw),role,iso()))
    if not cur.execute('SELECT id FROM rooms WHERE name=?',('Nhóm học tập',)).fetchone():
        admin_id = cur.execute('SELECT id FROM users WHERE username="admin"').fetchone()['id']
        cur.execute('INSERT INTO rooms(name,type,owner_id,background,created_at) VALUES(?,?,?,?,?)',('Nhóm học tập','group',admin_id,'#dff4ff',iso()))
        rid = cur.lastrowid
        for u in cur.execute('SELECT id FROM users').fetchall(): cur.execute('INSERT OR IGNORE INTO room_members VALUES(?,?)',(rid,u['id']))
    con.commit(); con.close()

def current_user():
    if 'user_id' not in session: return None
    con=db(); u=con.execute('SELECT id,name,username,role,avatar,bio,is_active FROM users WHERE id=?',(session['user_id'],)).fetchone(); con.close()
    return dict(u) if u else None

def login_required(f):
    @wraps(f)
    def w(*a,**kw):
        if 'user_id' not in session: return redirect(url_for('login'))
        return f(*a,**kw)
    return w

def admin_required(f):
    @wraps(f)
    def w(*a,**kw):
        u=current_user()
        if not u or u['role']!='admin': return jsonify({'ok':False,'error':'Bạn không có quyền admin'}),403
        return f(*a,**kw)
    return w

def user_json(row):
    d=dict(row); d['online']=d['id'] in online_users; return d

def save_upload(file, kind='files'):
    if not file or file.filename=='': return None, None
    name = secure_filename(file.filename)
    ext = os.path.splitext(name)[1].lower()
    new = f"{uuid.uuid4().hex}{ext}"
    folder = AVATAR_DIR if kind=='avatars' else FILE_DIR
    file.save(os.path.join(folder,new))
    url = f"/static/uploads/{kind}/{new}"
    return url, name

@app.route('/')
def index(): return redirect(url_for('chat' if 'user_id' in session else 'login'))
@app.route('/login', methods=['GET','POST'])
def login():
    err=None
    if request.method=='POST':
        username=request.form.get('username','').strip(); pw=request.form.get('password','')
        con=db(); u=con.execute('SELECT * FROM users WHERE username=?',(username,)).fetchone(); con.close()
        if u and u['is_active'] and check_password_hash(u['password'], pw):
            session['user_id']=u['id']; session['name']=u['name']; return redirect(url_for('chat'))
        err='Sai tài khoản/mật khẩu hoặc tài khoản đã bị khóa'
    return render_template('login.html', error=err)
@app.route('/register', methods=['GET','POST'])
def register():
    err=None
    if request.method=='POST':
        name=request.form.get('name','').strip(); username=request.form.get('username','').strip(); pw=request.form.get('password','')
        if not name or not username or len(pw)<4: err='Nhập đủ thông tin, mật khẩu từ 4 ký tự'
        else:
            try:
                con=db(); con.execute('INSERT INTO users(name,username,password,created_at) VALUES(?,?,?,?)',(name,username,generate_password_hash(pw),iso())); con.commit(); con.close(); return redirect(url_for('login'))
            except sqlite3.IntegrityError: err='Tên đăng nhập đã tồn tại'
    return render_template('register.html', error=err)
@app.route('/logout')
def logout(): session.clear(); return redirect(url_for('login'))
@app.route('/chat')
@login_required
def chat(): return render_template('chat.html', user=current_user())

@app.route('/api/users')
@login_required
def api_users():
    con=db(); rows=con.execute('SELECT id,name,username,role,avatar,bio,is_active FROM users WHERE id!=? ORDER BY name',(session['user_id'],)).fetchall(); con.close()
    return jsonify([user_json(r) for r in rows])
@app.route('/api/rooms')
@login_required
def api_rooms():
    con=db(); rows=con.execute('''SELECT r.*, (SELECT COUNT(*) FROM room_members m WHERE m.room_id=r.id) member_count
      FROM rooms r JOIN room_members rm ON rm.room_id=r.id WHERE rm.user_id=? ORDER BY r.id DESC''',(session['user_id'],)).fetchall(); con.close()
    return jsonify([dict(r) for r in rows])
@app.route('/api/messages/dm/<int:other>')
@login_required
def api_dm(other):
    me=session['user_id']; con=db(); rows=con.execute('''SELECT m.*,u.name sender_name,u.avatar sender_avatar FROM messages m JOIN users u ON u.id=m.sender_id
      WHERE ((sender_id=? AND receiver_id=?) OR (sender_id=? AND receiver_id=?)) AND room_id IS NULL ORDER BY m.id LIMIT 200''',(me,other,other,me)).fetchall(); con.close()
    return jsonify([dict(r) for r in rows])
@app.route('/api/messages/room/<int:rid>')
@login_required
def api_room_msgs(rid):
    con=db(); ok=con.execute('SELECT 1 FROM room_members WHERE room_id=? AND user_id=?',(rid,session['user_id'])).fetchone()
    if not ok: con.close(); return jsonify([])
    rows=con.execute('''SELECT m.*,u.name sender_name,u.avatar sender_avatar FROM messages m JOIN users u ON u.id=m.sender_id WHERE room_id=? ORDER BY m.id LIMIT 300''',(rid,)).fetchall(); con.close()
    return jsonify([dict(r) for r in rows])

@app.route('/api/profile/avatar', methods=['POST'])
@login_required
def upload_avatar():
    url,_=save_upload(request.files.get('avatar'),'avatars')
    if not url: return jsonify({'ok':False})
    con=db(); con.execute('UPDATE users SET avatar=? WHERE id=?',(url,session['user_id'])); con.commit(); con.close()
    socketio.emit('users_changed')
    return jsonify({'ok':True,'avatar':url})
@app.route('/api/upload', methods=['POST'])
@login_required
def upload_file():
    url,name=save_upload(request.files.get('file'),'files')
    if not url: return jsonify({'ok':False,'error':'Không có file'})
    return jsonify({'ok':True,'url':url,'name':name})

@app.route('/api/rooms', methods=['POST'])
@login_required
def create_room():
    data=request.json or {}; name=data.get('name','').strip(); bg=data.get('background','#dff4ff'); members=data.get('members',[])
    if not name: return jsonify({'ok':False,'error':'Tên nhóm trống'})
    con=db(); cur=con.cursor(); cur.execute('INSERT INTO rooms(name,type,owner_id,background,created_at) VALUES(?,?,?,?,?)',(name,'group',session['user_id'],bg,iso())); rid=cur.lastrowid
    members=set([int(x) for x in members if str(x).isdigit()]); members.add(session['user_id'])
    for uid in members: cur.execute('INSERT OR IGNORE INTO room_members VALUES(?,?)',(rid,uid))
    con.commit(); con.close(); socketio.emit('rooms_changed'); return jsonify({'ok':True,'id':rid})
@app.route('/api/rooms/<int:rid>', methods=['PUT','DELETE'])
@login_required
def edit_room(rid):
    con=db(); room=con.execute('SELECT * FROM rooms WHERE id=?',(rid,)).fetchone()
    if not room or room['owner_id']!=session['user_id']: con.close(); return jsonify({'ok':False,'error':'Không có quyền'}),403
    if request.method=='DELETE':
        con.execute('DELETE FROM messages WHERE room_id=?',(rid,)); con.execute('DELETE FROM room_members WHERE room_id=?',(rid,)); con.execute('DELETE FROM rooms WHERE id=?',(rid,)); con.commit(); con.close(); socketio.emit('room_deleted',{'room_id':rid}); return jsonify({'ok':True})
    data=request.json or {}; name=data.get('name',room['name']).strip(); bg=data.get('background',room['background']); members=set([int(x) for x in data.get('members',[]) if str(x).isdigit()]); members.add(session['user_id'])
    con.execute('UPDATE rooms SET name=?, background=? WHERE id=?',(name,bg,rid)); con.execute('DELETE FROM room_members WHERE room_id=?',(rid,))
    for uid in members: con.execute('INSERT OR IGNORE INTO room_members VALUES(?,?)',(rid,uid))
    con.commit(); con.close(); socketio.emit('room_updated',{'room_id':rid,'name':name,'background':bg}); socketio.emit('rooms_changed'); return jsonify({'ok':True})

@app.route('/admin')
@login_required
def admin_page():
    if current_user()['role']!='admin': return redirect(url_for('chat'))
    return render_template('admin.html', user=current_user())
@app.route('/api/admin/users')
@login_required
@admin_required
def admin_users():
    con=db(); rows=con.execute('SELECT id,name,username,role,avatar,is_active,created_at FROM users ORDER BY id DESC').fetchall(); con.close(); return jsonify([user_json(r) for r in rows])
@app.route('/api/admin/users/<int:uid>', methods=['PUT','DELETE'])
@login_required
@admin_required
def admin_user_edit(uid):
    if uid==session['user_id']: return jsonify({'ok':False,'error':'Không tự sửa chính mình'}),400
    con=db()
    if request.method=='DELETE': con.execute('DELETE FROM users WHERE id=?',(uid,))
    else:
        data=request.json or {}; con.execute('UPDATE users SET role=?, is_active=? WHERE id=?',(data.get('role','user'),1 if data.get('is_active') else 0,uid))
    con.commit(); con.close(); socketio.emit('users_changed'); return jsonify({'ok':True})

@socketio.on('connect')
def on_connect():
    if 'user_id' not in session: return False
    uid=session['user_id']; online_users[uid]={'sid':request.sid,'name':session.get('name','')}; sid_users[request.sid]=uid
    join_room(f'user_{uid}')
    con=db(); rooms=con.execute('SELECT room_id FROM room_members WHERE user_id=?',(uid,)).fetchall(); con.close()
    for r in rooms: join_room(f'room_{r["room_id"]}')
    emit('online_changed', broadcast=True)
@socketio.on('disconnect')
def on_disconnect():
    uid=sid_users.pop(request.sid,None)
    if uid: online_users.pop(uid,None); emit('online_changed', broadcast=True)

def insert_msg(sender, receiver=None, room=None, content='', msg_type='text', file_url=None, file_name=None):
    con=db(); cur=con.cursor(); cur.execute('INSERT INTO messages(sender_id,receiver_id,room_id,content,msg_type,file_url,file_name,created_at) VALUES(?,?,?,?,?,?,?,?)',(sender,receiver,room,content,msg_type,file_url,file_name,now())); mid=cur.lastrowid
    row=con.execute('SELECT m.*,u.name sender_name,u.avatar sender_avatar FROM messages m JOIN users u ON u.id=m.sender_id WHERE m.id=?',(mid,)).fetchone(); con.commit(); con.close(); return dict(row)
@socketio.on('send_dm')
def send_dm(data):
    if 'user_id' not in session: return
    msg=insert_msg(session['user_id'], receiver=int(data['receiver_id']), content=data.get('content',''), msg_type=data.get('msg_type','text'), file_url=data.get('file_url'), file_name=data.get('file_name'))
    emit('new_dm',msg,room=f'user_{msg["receiver_id"]}'); emit('new_dm',msg,room=f'user_{msg["sender_id"]}')
@socketio.on('send_room')
def send_room(data):
    if 'user_id' not in session: return
    rid=int(data['room_id']); con=db(); ok=con.execute('SELECT 1 FROM room_members WHERE room_id=? AND user_id=?',(rid,session['user_id'])).fetchone(); con.close()
    if not ok: return
    msg=insert_msg(session['user_id'], room=rid, content=data.get('content',''), msg_type=data.get('msg_type','text'), file_url=data.get('file_url'), file_name=data.get('file_name'))
    emit('new_room',msg,room=f'room_{rid}')
@socketio.on('typing')
def typing(data): emit('typing',{'from':session.get('name'),'target':data}, broadcast=True, include_self=False)
@socketio.on('webrtc_signal')
def webrtc_signal(data):
    # Chuyển offer/answer/ice/end tới người nhận, media truyền P2P WebRTC
    to=int(data.get('to_user_id')); data['from_user_id']=session['user_id']; data['from_name']=session.get('name')
    emit('webrtc_signal', data, room=f'user_{to}')

if __name__=='__main__':
    init_db(); socketio.run(app, host='0.0.0.0', port=5000, debug=True, allow_unsafe_werkzeug=True)
