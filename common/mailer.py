#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""公共发邮件封装：从环境变量读取 Secret，脚本本身不含任何授权码。"""
import os, smtplib, ssl
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.header import Header
from email.utils import formataddr


def send_mail(subject, html, plain, env, sender_name, timeout=20):
    """env: dict，至少含 SENDER / RECEIVER / SMTP_HOST / SMTP_PORT；授权码从 MAIL_PASSWORD 环境变量读。
    sender_name: 发件人显示名（任务简述），Subject 由调用方传结果摘要。"""
    sender = env["SENDER"]
    receiver = env["RECEIVER"]
    password = os.environ["MAIL_PASSWORD"]  # Secret 只从环境变量来
    host = env["SMTP_HOST"]
    port = int(env["SMTP_PORT"])

    msg = MIMEMultipart("alternative")
    # Sender = 任务简述（显示名），Subject = 结果摘要
    msg["From"] = formataddr((str(Header(sender_name, "utf-8")), sender))
    msg["To"] = receiver
    msg["Subject"] = Header(subject, "utf-8")
    msg.attach(MIMEText(plain, "plain", "utf-8"))
    msg.attach(MIMEText(html, "html", "utf-8"))

    ctx = ssl.create_default_context()
    with smtplib.SMTP_SSL(host, port, context=ctx, timeout=timeout) as s:
        s.login(sender, password)
        s.sendmail(sender, [receiver], msg.as_string())
