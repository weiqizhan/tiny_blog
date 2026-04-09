import os
import markdown
import re
from flask import Flask, render_template, request, redirect, url_for, flash
from flask_login import LoginManager, UserMixin, login_user, login_required, logout_user
from flask_sqlalchemy import SQLAlchemy
from datetime import datetime

app = Flask(__name__)
app.config['SECRET_KEY'] = 'my-simple-blog-lightweight'
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///blog.db'
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
app.config['UPLOAD_FOLDER'] = os.path.join('static', 'uploads')
os.makedirs(app.config['UPLOAD_FOLDER'], exist_ok=True)

db = SQLAlchemy(app)
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'login'
login_manager.login_message = '请输入密码进入博客'
login_manager.login_message_category = 'info'

# ------------------------------
# 数据库模型
# ------------------------------
class Category(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(50), unique=True, nullable=False)
    articles = db.relationship('Article', backref='category', lazy=True)

class Article(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    title = db.Column(db.String(200), nullable=False)
    content = db.Column(db.Text, nullable=False)
    image = db.Column(db.String(255))
    create_time = db.Column(db.DateTime, default=datetime.now)
    category_id = db.Column(db.Integer, db.ForeignKey('category.id'))

class Comment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    content = db.Column(db.Text, nullable=False)
    create_time = db.Column(db.DateTime, default=datetime.now)
    article_id = db.Column(db.Integer, db.ForeignKey('article.id'), nullable=False)

class Admin(UserMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    password = db.Column(db.String(100), nullable=False)

@login_manager.user_loader
def load_user(user_id):
    return Admin.query.get(int(user_id))

# ------------------------------
# 密码登录页
# ------------------------------
@app.route('/login', methods=['GET', 'POST'])
def login():
    if not Admin.query.first():
        admin = Admin(password='123456')
        db.session.add(admin)
        db.session.commit()

    if request.method == 'POST':
        pwd = request.form.get('password')
        admin = Admin.query.first()
        if admin and admin.password == pwd:
            login_user(admin)
            next_page = request.args.get('next')
            return redirect(next_page or url_for('index'))
        flash('密码错误')
    return render_template('login.html')

@app.route('/logout')
@login_required
def logout():
    logout_user()
    return redirect(url_for('login'))

# ------------------------------
# 前端页面
# ------------------------------
@app.route('/')
@login_required
def index():
    cid = request.args.get('category')
    if cid:
        articles = Article.query.filter_by(category_id=cid).order_by(Article.create_time.desc()).all()
    else:
        articles = Article.query.order_by(Article.create_time.desc()).all()
     # 2. 给每篇文章渲染 markdown + 清理标签
    for article in articles:
        # 渲染 markdown
        html = markdown.markdown(article.content, extensions=['fenced_code'])
        article.content = re.sub(r'<a ', '<a target="_blank" ', html)
        plain_text = article.content
        # 截取摘要（120字）
        article.content = plain_text[:120] + '...' if len(plain_text) > 120 else plain_text
    categories = Category.query.all()
    return render_template('index.html', articles=articles, categories=categories)

@app.route('/article/<int:id>')
@login_required
def article(id):
    art = Article.query.get_or_404(id)
    md_html = markdown.markdown(art.content, extensions=['fenced_code'])
    art.content = re.sub(r'<a ', '<a target="_blank" ', md_html)
    comments = Comment.query.filter_by(article_id=id).order_by(Comment.create_time.asc()).all()
    return render_template('article.html', article=art, comments=comments)

@app.route('/comment/<int:aid>', methods=['POST'])
@login_required
def comment(aid):
    content = request.form.get('content')
    if content:
        c = Comment(content=content, article_id=aid)
        db.session.add(c)
        db.session.commit()
    return redirect(url_for('article', id=aid))

# ------------------------------
# 评论删除（新增）
# ------------------------------
@app.route('/admin/comment/delete/<int:id>')
@login_required
def comment_del(id):
    c = Comment.query.get_or_404(id)
    aid = c.article_id
    db.session.delete(c)
    db.session.commit()
    return redirect(url_for('article', id=aid))

# ------------------------------
# 文章编辑（新增）
# ------------------------------
@app.route('/admin/article/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def article_edit(id):
    art = Article.query.get_or_404(id)
    cats = Category.query.all()
    if request.method == 'POST':
        art.title = request.form.get('title')
        art.content = request.form.get('content')
        art.category_id = request.form.get('category_id')
        img = request.files.get('image')
        if img and img.filename:
            art.image = img.filename
            img.save(os.path.join(app.config['UPLOAD_FOLDER'], art.image))
        db.session.commit()
        return redirect(url_for('admin_article'))
    return render_template('admin/edit.html', article=art, categories=cats)


# ------------------------------
# 后台管理
# ------------------------------
# ------------------------------
# 分类管理（增 + 删 + 改）
# ------------------------------
@app.route('/admin/category', methods=['GET', 'POST'])
@login_required
def admin_category():
    if request.method == 'POST':
        name = request.form.get('name').strip()
        if name and not Category.query.filter_by(name=name).first():
            db.session.add(Category(name=name))
            db.session.commit()
    cats = Category.query.all()
    return render_template('admin/category.html', categories=cats)

# 分类删除
@app.route('/admin/category/delete/<int:id>')
@login_required
def category_del(id):
    cat = Category.query.get_or_404(id)
    # 把该分类下的文章设为未分类
    Article.query.filter_by(category_id=id).update({Article.category_id: None})
    db.session.delete(cat)
    db.session.commit()
    return redirect(url_for('admin_category'))

# 分类编辑
@app.route('/admin/category/edit/<int:id>', methods=['GET', 'POST'])
@login_required
def category_edit(id):
    cat = Category.query.get_or_404(id)
    if request.method == 'POST':
        name = request.form.get('name').strip()
        if name and not Category.query.filter_by(name=name).first():
            cat.name = name
            db.session.commit()
            return redirect(url_for('admin_category'))
    return render_template('admin/edit_category.html', category=cat)

@app.route('/admin/article')
@login_required
def admin_article():
    articles = Article.query.order_by(Article.create_time.desc()).all()
    cats = Category.query.all()
    return render_template('admin/article.html', articles=articles, categories=cats)

@app.route('/admin/article/add', methods=['POST'])
@login_required
def article_add():
    title = request.form.get('title')
    content = request.form.get('content')
    cid = request.form.get('category_id')
    img = request.files.get('image')
    fname = None
    if img and img.filename:
        fname = img.filename
        img.save(os.path.join(app.config['UPLOAD_FOLDER'], fname))
    db.session.add(Article(title=title, content=content, category_id=cid, image=fname))
    db.session.commit()
    return redirect(url_for('admin_article'))

@app.route('/admin/article/delete/<int:id>')
@login_required
def article_del(id):
    art = Article.query.get_or_404(id)
    Comment.query.filter_by(article_id=id).delete()
    db.session.delete(art)
    db.session.commit()
    return redirect(url_for('admin_article'))

# ------------------------------
# 启动
# ------------------------------
if __name__ == '__main__':
    with app.app_context():
        db.create_all()
    app.run(debug=True, host='0.0.0.0')