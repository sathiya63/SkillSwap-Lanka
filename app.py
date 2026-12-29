import os
from datetime import datetime
from functools import wraps
from flask import Flask, Response, abort, flash, g, redirect, render_template, request, session, url_for
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash
from sqlalchemy import or_

app = Flask(__name__)
database_url = os.environ.get("DATABASE_URL", "sqlite:///skillswap.db")
if database_url.startswith("postgres://"):
    database_url = database_url.replace("postgres://", "postgresql+psycopg://", 1)
elif database_url.startswith("postgresql://"):
    database_url = database_url.replace("postgresql://", "postgresql+psycopg://", 1)
app.config.update(
    SECRET_KEY=os.environ.get("SECRET_KEY", "dev-only-change-this"),
    SQLALCHEMY_DATABASE_URI=database_url,
    SQLALCHEMY_TRACK_MODIFICATIONS=False,
    SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Lax",
    SESSION_COOKIE_SECURE=os.environ.get("COOKIE_SECURE", "false").lower() == "true",
)
db = SQLAlchemy(app)
AREAS = ["Colombo","Gampaha","Ragama","Negombo","Kandy","Galle","Matara","Kurunegala","Jaffna","Kalutara","Other"]
CATEGORIES = {"skill":"Skill exchange","job":"Opportunities","item":"Items"}
class User(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    name=db.Column(db.String(70),nullable=False)
    email=db.Column(db.String(160),unique=True,nullable=False,index=True)
    password_hash=db.Column(db.String(255),nullable=False)
    area=db.Column(db.String(70),nullable=False)
    skills=db.Column(db.String(300),default="")
    created_at=db.Column(db.DateTime,default=datetime.utcnow)
    posts=db.relationship("Post",backref="owner",cascade="all, delete-orphan")
class Post(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    user_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False,index=True)
    category=db.Column(db.String(12),nullable=False,index=True)
    title=db.Column(db.String(110),nullable=False)
    description=db.Column(db.String(2200),nullable=False)
    area=db.Column(db.String(70),nullable=False,index=True)
    offer=db.Column(db.String(180),default="")
    created_at=db.Column(db.DateTime,default=datetime.utcnow,index=True)
    active=db.Column(db.Boolean,default=True,index=True)
class SwapRequest(db.Model):
    id=db.Column(db.Integer,primary_key=True)
    post_id=db.Column(db.Integer,db.ForeignKey("post.id"),nullable=False)
    sender_id=db.Column(db.Integer,db.ForeignKey("user.id"),nullable=False)
    message=db.Column(db.String(700),nullable=False)
    status=db.Column(db.String(20),default="pending")
    created_at=db.Column(db.DateTime,default=datetime.utcnow)
    post=db.relationship("Post")
    sender=db.relationship("User")

def current_user():
    uid=session.get("user_id")
    return db.session.get(User,uid) if uid else None
@app.before_request
def load_user():
    g.user=current_user()
    if "csrf" not in session:
        import secrets
        session["csrf"]=secrets.token_urlsafe(32)
    if request.method=="POST":
        from hmac import compare_digest
        if not compare_digest(str(session.get("csrf","")),str(request.form.get("csrf",""))):
            abort(400)
@app.context_processor
def inject_globals():
    return {"areas":AREAS,"categories":CATEGORIES,"csrf":session.get("csrf",""),"year":datetime.utcnow().year}
def login_required(fn):
    @wraps(fn)
    def wrapper(*a,**kw):
        if not g.user:
            flash("Please sign in to continue.","info")
            return redirect(url_for("login"))
        return fn(*a,**kw)
    return wrapper
def get_post(pid):
    post=db.get_or_404(Post,pid)
    if not post.active and (not g.user or g.user.id!=post.user_id):
        abort(404)
    return post
@app.get("/")
def home():
    recent=Post.query.filter_by(active=True).order_by(Post.created_at.desc()).limit(6).all()
    counts={k:Post.query.filter_by(category=k,active=True).count() for k in CATEGORIES}
    return render_template("home.html",recent=recent,counts=counts)
@app.get("/sitemap.xml")
def sitemap():
    from xml.sax.saxutils import escape

    base_url = "https://skillswap-lanka.ethiodeploy.app"
    urls = [
        base_url + url_for("home"),
        base_url + url_for("explore"),
    ]
    public_posts = Post.query.filter_by(active=True).order_by(Post.created_at.desc()).all()
    urls.extend(base_url + url_for("detail", pid=post.id) for post in public_posts)

    entries = "".join(
        f"<url><loc>{escape(url)}</loc></url>" for url in urls
    )
    xml = (
        '<?xml version="1.0" encoding="UTF-8"?>'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
        + entries +
        '</urlset>'
    )
    return Response(xml, mimetype="application/xml")

@app.get("/robots.txt")
def robots():
    content = (
        "User-agent: *\\n"
        "Allow: /\\n"
        "Disallow: /dashboard\\n"
        "Disallow: /admin\\n"
        "Sitemap: https://skillswap-lanka.ethiodeploy.app/sitemap.xml\\n"
    )
    return Response(content, mimetype="text/plain")

@app.get("/explore")
def explore():
    category=request.args.get("category","")
    area=request.args.get("area","")
    q=request.args.get("q","").strip()[:100]
    query=Post.query.filter_by(active=True)
    if category in CATEGORIES: query=query.filter_by(category=category)
    if area in AREAS: query=query.filter_by(area=area)
    if q: query=query.filter(or_(Post.title.ilike(f"%{q}%"),Post.description.ilike(f"%{q}%"),Post.offer.ilike(f"%{q}%")))
    posts=query.order_by(Post.created_at.desc()).limit(120).all()
    return render_template("explore.html",posts=posts,category=category,area=area,q=q)
@app.route("/register",methods=["GET","POST"])
def register():
    if g.user: return redirect(url_for("dashboard"))
    if request.method=="POST":
        name=request.form.get("name","").strip()[:70]
        email=request.form.get("email","").strip().lower()[:160]
        password=request.form.get("password","")
        area=request.form.get("area","")
        skills=request.form.get("skills","").strip()[:300]
        if len(name)<2 or "@" not in email or area not in AREAS or len(password)<8:
            flash("Enter valid details. Use a password with at least 8 characters.","error")
        elif User.query.filter_by(email=email).first():
            flash("That email is already registered. Please sign in.","error")
        else:
            user=User(name=name,email=email,password_hash=generate_password_hash(password),area=area,skills=skills)
            db.session.add(user); db.session.commit()
            session.clear(); session["user_id"]=user.id
            import secrets
            session["csrf"]=secrets.token_urlsafe(32)
            return redirect(url_for("dashboard"))
    return render_template("auth.html",mode="register")
@app.route("/login",methods=["GET","POST"])
def login():
    if g.user: return redirect(url_for("dashboard"))
    if request.method=="POST":
        email=request.form.get("email","").strip().lower()
        user=User.query.filter_by(email=email).first()
        if user and check_password_hash(user.password_hash,request.form.get("password","")):
            session.clear(); session["user_id"]=user.id
            import secrets
            session["csrf"]=secrets.token_urlsafe(32)
            return redirect(url_for("dashboard"))
        flash("Email or password is incorrect.","error")
    return render_template("auth.html",mode="login")
@app.post("/logout")
@login_required
def logout():
    session.clear(); flash("You have signed out.","success")
    return redirect(url_for("home"))
@app.get("/dashboard")
@login_required
def dashboard():
    my_posts=Post.query.filter_by(user_id=g.user.id).order_by(Post.created_at.desc()).all()
    incoming=SwapRequest.query.join(Post).filter(Post.user_id==g.user.id).order_by(SwapRequest.created_at.desc()).limit(20).all()
    outgoing=SwapRequest.query.filter_by(sender_id=g.user.id).order_by(SwapRequest.created_at.desc()).limit(20).all()
    return render_template("dashboard.html",posts=my_posts,incoming=incoming,outgoing=outgoing)
def validate_post():
    category=request.form.get("category","")
    title=request.form.get("title","").strip()
    description=request.form.get("description","").strip()
    area=request.form.get("area","")
    offer=request.form.get("offer","").strip()
    if category not in CATEGORIES:return None,"Choose a valid category."
    if not 4<=len(title)<=110:return None,"Title must be 4–110 characters."
    if not 15<=len(description)<=2200:return None,"Description must be 15–2,200 characters."
    if area not in AREAS:return None,"Choose a listed area."
    if len(offer)>180:return None,"Exchange details are too long."
    return (category,title,description,area,offer),None
@app.route("/post/new",methods=["GET","POST"])
@login_required
def new_post():
    if request.method=="POST":
        data,error=validate_post()
        if error: flash(error,"error")
        else:
            post=Post(user_id=g.user.id,category=data[0],title=data[1],description=data[2],area=data[3],offer=data[4])
            db.session.add(post); db.session.commit()
            return redirect(url_for("detail",pid=post.id))
    return render_template("post_form.html",post=None)
@app.get("/post/<int:pid>")
def detail(pid):
    return render_template("detail.html",post=get_post(pid))
@app.route("/post/<int:pid>/edit",methods=["GET","POST"])
@login_required
def edit_post(pid):
    post=get_post(pid)
    if post.user_id!=g.user.id: abort(403)
    if request.method=="POST":
        data,error=validate_post()
        if error: flash(error,"error")
        else:
            post.category,post.title,post.description,post.area,post.offer=data
            db.session.commit(); flash("Listing updated.","success")
            return redirect(url_for("detail",pid=pid))
    return render_template("post_form.html",post=post)
@app.post("/post/<int:pid>/close")
@login_required
def close_post(pid):
    post=get_post(pid)
    if post.user_id!=g.user.id: abort(403)
    post.active=False; db.session.commit()
    flash("Listing marked as closed.","success")
    return redirect(url_for("dashboard"))
@app.post("/post/<int:pid>/request")
@login_required
def request_swap(pid):
    post=get_post(pid)
    if post.user_id==g.user.id: abort(403)
    message=request.form.get("message","").strip()[:700]
    if len(message)<10:
        flash("Please write a short message (at least 10 characters).","error")
    elif SwapRequest.query.filter_by(post_id=pid,sender_id=g.user.id).first():
        flash("You have already contacted the listing owner about this post.","info")
    else:
        db.session.add(SwapRequest(post_id=pid,sender_id=g.user.id,message=message))
        db.session.commit(); flash("Your request was sent.","success")
    return redirect(url_for("detail",pid=pid))
@app.post("/request/<int:rid>/status")
@login_required
def request_status(rid):
    item=db.get_or_404(SwapRequest,rid)
    if item.post.user_id!=g.user.id: abort(403)
    status=request.form.get("status")
    if status not in ("accepted","declined"): abort(400)
    item.status=status; db.session.commit()
    return redirect(url_for("dashboard"))
@app.get("/admin")
@login_required
def admin():
    if not os.environ.get("ADMIN_EMAIL") or g.user.email.lower()!=os.environ["ADMIN_EMAIL"].lower(): abort(404)
    stats={"users":User.query.count(),"posts":Post.query.count(),"requests":SwapRequest.query.count()}
    posts=Post.query.order_by(Post.created_at.desc()).limit(30).all()
    return render_template("admin.html",stats=stats,posts=posts)
@app.get("/health")
def health():
    return {"status":"ok","service":"skillswap-lanka"}, 200
@app.errorhandler(404)
def not_found(_): return render_template("error.html",code=404,message="We couldn't find that page."),404
@app.errorhandler(403)
def forbidden(_): return render_template("error.html",code=403,message="You don't have permission to do that."),403
@app.errorhandler(400)
def bad_request(_): return render_template("error.html",code=400,message="Your request could not be verified. Refresh and try again."),400
with app.app_context():
    db.create_all()
if __name__=="__main__":
    app.run(debug=True)
