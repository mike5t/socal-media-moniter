"""
Social Listening Agent Dashboard - Terminal Style
Dark theme with green/red accents, multi-column layout
# RELOAD TRIGGER v2 - 2026-01-10 21:17
"""

import os
import sys
from datetime import datetime, timedelta

import streamlit as st
import plotly.express as px
import plotly.graph_objects as go
import pandas as pd

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from storage.db import init_db, session_scope
from storage.models import Post, Sentiment, Keyword
from processors.summarizer import Summarizer
from sqlalchemy import func, desc


# Page configuration - DARK THEME
st.set_page_config(
    page_title="Social Intelligence Terminal",
    page_icon="🖥️",
    layout="wide",
    initial_sidebar_state="collapsed"
)

# Terminal-style dark CSS
st.markdown("""
<style>
    /* Main dark theme */
    .stApp {
        background-color: #0a0a0a !important;
    }
    
    /* Hide default Streamlit elements */
    #MainMenu {visibility: hidden;}
    footer {visibility: hidden;}
    header {visibility: hidden;}
    
    /* Terminal font */
    * {
        font-family: 'SF Mono', 'Monaco', 'Inconsolata', 'Fira Mono', monospace !important;
    }
    
    /* Custom scrollbar */
    ::-webkit-scrollbar {
        width: 6px;
        background: #0a0a0a;
    }
    ::-webkit-scrollbar-thumb {
        background: #333;
        border-radius: 3px;
    }
    
    /* Section headers */
    .section-header {
        color: #666;
        font-size: 11px;
        letter-spacing: 2px;
        text-transform: uppercase;
        border-bottom: 1px solid #222;
        padding-bottom: 8px;
        margin-bottom: 12px;
    }
    
    /* Feed item */
    .feed-item {
        background: #111;
        border-left: 3px solid #333;
        padding: 12px;
        margin-bottom: 8px;
        border-radius: 0 4px 4px 0;
    }
    
    .feed-item:hover {
        background: #1a1a1a;
        border-left-color: #00ff88;
    }
    
    .feed-source {
        color: #666;
        font-size: 10px;
        text-transform: uppercase;
        letter-spacing: 1px;
    }
    
    .feed-title {
        color: #fff;
        font-size: 13px;
        margin: 6px 0;
        line-height: 1.4;
    }
    
    .feed-time {
        color: #444;
        font-size: 10px;
    }
    
    /* Alert badges */
    .alert-badge {
        background: #ff3333;
        color: #fff;
        padding: 2px 6px;
        border-radius: 3px;
        font-size: 9px;
        margin-left: 8px;
    }
    
    /* Positive/Negative colors */
    .positive { color: #00ff88 !important; }
    .negative { color: #ff4444 !important; }
    .neutral { color: #888 !important; }
    
    /* Stat card */
    .stat-card {
        background: #111;
        border: 1px solid #222;
        padding: 16px;
        border-radius: 4px;
        text-align: center;
    }
    
    .stat-value {
        font-size: 28px;
        font-weight: bold;
        color: #fff;
    }
    
    .stat-label {
        color: #666;
        font-size: 10px;
        text-transform: uppercase;
        letter-spacing: 1px;
        margin-top: 4px;
    }
    
    /* Main character box */
    .main-character {
        background: #111;
        border: 1px solid #222;
        padding: 24px;
        text-align: center;
        border-radius: 4px;
    }
    
    .main-character-label {
        color: #666;
        font-size: 10px;
        text-transform: uppercase;
        letter-spacing: 2px;
    }
    
    .main-character-name {
        color: #fff;
        font-size: 32px;
        font-weight: bold;
        margin: 12px 0;
    }
    
    .main-character-count {
        color: #00ff88;
        font-size: 12px;
    }
    
    /* Heatmap tile */
    .heatmap-tile {
        padding: 12px 8px;
        text-align: center;
        border-radius: 4px;
        margin: 2px;
    }
    
    .heatmap-label {
        font-size: 10px;
        color: rgba(255,255,255,0.7);
    }
    
    .heatmap-value {
        font-size: 14px;
        font-weight: bold;
    }
    
    /* Terminal title bar */
    .terminal-bar {
        background: #111;
        border-bottom: 1px solid #222;
        padding: 12px 20px;
        margin: -1rem -1rem 1rem -1rem;
        display: flex;
        align-items: center;
        justify-content: space-between;
    }
    
    .terminal-title {
        color: #00ff88;
        font-size: 14px;
        font-weight: bold;
        letter-spacing: 2px;
    }
    
    .terminal-status {
        color: #00ff88;
        font-size: 11px;
    }
    
    .terminal-status::before {
        content: "●";
        margin-right: 6px;
    }
    
    /* Hide Streamlit widgets background */
    .stTextInput > div > div {
        background: #111 !important;
        border: 1px solid #333 !important;
        color: #fff !important;
    }
    
    .stButton > button {
        background: #1a1a1a !important;
        border: 1px solid #333 !important;
        color: #00ff88 !important;
    }
    
    .stButton > button:hover {
        background: #222 !important;
        border-color: #00ff88 !important;
    }
    
    /* Input text color */
    input {
        color: #fff !important;
    }
    
    /* Expander */
    .streamlit-expanderHeader {
        background: #111 !important;
        color: #888 !important;
    }
</style>
""", unsafe_allow_html=True)


# Initialize database
@st.cache_resource
def get_db():
    init_db()
    return True


def get_time_ago(dt):
    """Convert datetime to time ago string."""
    now = datetime.utcnow()
    diff = now - dt
    
    if diff.days > 0:
        return f"{diff.days}d ago"
    elif diff.seconds >= 3600:
        return f"{diff.seconds // 3600}h ago"
    elif diff.seconds >= 60:
        return f"{diff.seconds // 60}m ago"
    else:
        return "just now"


def render_feed_item(source, title, content, sentiment, time_ago, url=None):
    """Render a single feed item with clickable link."""
    sentiment_class = sentiment.lower() if sentiment else "neutral"
    alert_html = '<span class="alert-badge">ALERT</span>' if sentiment == "Negative" else ""
    
    # Make the item clickable if URL exists
    if url:
        st.markdown(f"""
        <a href="{url}" target="_blank" style="text-decoration: none;">
            <div class="feed-item" style="cursor: pointer;">
                <div class="feed-source">{source} {alert_html}</div>
                <div class="feed-title">{content[:120]}{'...' if len(content) > 120 else ''}</div>
                <div class="feed-time">{time_ago} • Click to view →</div>
            </div>
        </a>
        """, unsafe_allow_html=True)
    else:
        st.markdown(f"""
        <div class="feed-item">
            <div class="feed-source">{source} {alert_html}</div>
            <div class="feed-title">{content[:120]}{'...' if len(content) > 120 else ''}</div>
            <div class="feed-time">{time_ago}</div>
        </div>
        """, unsafe_allow_html=True)


def render_stat_card(value, label, color="white"):
    """Render a stat card."""
    st.markdown(f"""
    <div class="stat-card">
        <div class="stat-value" style="color: {color};">{value}</div>
        <div class="stat-label">{label}</div>
    </div>
    """, unsafe_allow_html=True)


def render_heatmap_tile(label, value, is_positive):
    """Render a heatmap tile."""
    if is_positive:
        bg_color = f"rgba(0, 255, 136, {min(abs(value) / 100, 0.8)})"
        text_color = "#00ff88"
    else:
        bg_color = f"rgba(255, 68, 68, {min(abs(value) / 100, 0.8)})"
        text_color = "#ff4444"
    
    sign = "+" if value > 0 else ""
    st.markdown(f"""
    <div class="heatmap-tile" style="background: {bg_color};">
        <div class="heatmap-label">{label}</div>
        <div class="heatmap-value" style="color: {text_color};">{sign}{value:.1f}%</div>
    </div>
    """, unsafe_allow_html=True)


def main():
    """Main dashboard function."""
    get_db()
    
    # Terminal title bar
    st.markdown("""
    <div class="terminal-bar">
        <div class="terminal-title">SOCIAL INTELLIGENCE TERMINAL</div>
        <div class="terminal-status">LIVE</div>
    </div>
    """, unsafe_allow_html=True)
    
    # Get data
    summarizer = Summarizer()
    stats = summarizer.get_sentiment_stats(days=7)
    trends = summarizer.get_trends(days=7)
    sources = summarizer.get_subreddit_breakdown(days=7)
    
    # === TOP ROW: Stats + Main Character + Sentiment Heatmap ===
    col1, col2, col3, col4, col5 = st.columns([1, 1, 1.5, 2, 1.5])
    
    with col1:
        st.markdown('<div class="section-header">TOTAL MENTIONS</div>', unsafe_allow_html=True)
        render_stat_card(stats['total'], "ANALYZED", "#fff")
    
    with col2:
        st.markdown('<div class="section-header">SENTIMENT SCORE</div>', unsafe_allow_html=True)
        score = stats['positive_pct'] - stats['negative_pct']
        color = "#00ff88" if score > 0 else "#ff4444"
        render_stat_card(f"{score:+.0f}", "NET SCORE", color)
    
    with col3:
        st.markdown('<div class="section-header">TODAY\'S MAIN TOPIC</div>', unsafe_allow_html=True)
        # Get top source/topic
        top_source = sources[0]['subreddit'] if sources else "N/A"
        top_count = sources[0]['total'] if sources else 0
        st.markdown(f"""
        <div class="main-character">
            <div class="main-character-label">MOST DISCUSSED</div>
            <div class="main-character-name">{top_source}</div>
            <div class="main-character-count">{top_count} mentions</div>
        </div>
        """, unsafe_allow_html=True)
    
    with col4:
        st.markdown('<div class="section-header">SENTIMENT HEATMAP</div>', unsafe_allow_html=True)
        hm1, hm2, hm3 = st.columns(3)
        with hm1:
            render_heatmap_tile("Positive", stats['positive_pct'], True)
        with hm2:
            render_heatmap_tile("Negative", -stats['negative_pct'], False)
        with hm3:
            render_heatmap_tile("Neutral", stats['neutral_pct'] - 50, stats['neutral_pct'] > 50)
    
    with col5:
        st.markdown('<div class="section-header">ALERT STATUS</div>', unsafe_allow_html=True)
        alert_color = "#00ff88" if stats['negative'] == 0 else "#ff4444"
        alert_text = "ALL CLEAR" if stats['negative'] < 3 else f"{stats['negative']} ALERTS"
        render_stat_card(alert_text, "NEGATIVE MENTIONS", alert_color)
    
    st.markdown("<br>", unsafe_allow_html=True)
    
    # === MAIN CONTENT: Multi-column feeds ===
    feed_col1, feed_col2, feed_col3, feed_col4 = st.columns(4)
    
    # Extract data inside session to avoid DetachedInstanceError
    with session_scope() as session:
        # Get posts by sentiment - extract to dicts
        def extract_post(post, sent):
            return {
                'subreddit': post.subreddit,
                'content': post.content,
                'created_at': post.created_at,
                'url': post.url,
                'sentiment': sent.sentiment if sent else 'Unknown'
            }
        
        positive_posts = [
            extract_post(post, sent) 
            for post, sent in session.query(Post, Sentiment).join(Sentiment).filter(
                Sentiment.sentiment == "Positive"
            ).order_by(desc(Post.created_at)).limit(5).all()
        ]
        
        negative_posts = [
            extract_post(post, sent) 
            for post, sent in session.query(Post, Sentiment).join(Sentiment).filter(
                Sentiment.sentiment == "Negative"
            ).order_by(desc(Post.created_at)).limit(5).all()
        ]
        
        neutral_posts = [
            extract_post(post, sent) 
            for post, sent in session.query(Post, Sentiment).join(Sentiment).filter(
                Sentiment.sentiment == "Neutral"
            ).order_by(desc(Post.created_at)).limit(5).all()
        ]
    
    with feed_col1:
        st.markdown(f'<div class="section-header">POSITIVE FEED <span class="positive">↑</span></div>', unsafe_allow_html=True)
        for post in positive_posts:
            render_feed_item(
                post['subreddit'],
                "",
                post['content'],
                "Positive",
                get_time_ago(post['created_at']),
                post['url']
            )
        if not positive_posts:
            st.markdown('<div style="color: #444; padding: 20px;">No positive mentions</div>', unsafe_allow_html=True)
    
    with feed_col2:
        st.markdown(f'<div class="section-header">NEGATIVE FEED <span class="negative">↓</span></div>', unsafe_allow_html=True)
        for post in negative_posts:
            render_feed_item(
                post['subreddit'],
                "",
                post['content'],
                "Negative",
                get_time_ago(post['created_at']),
                post['url']
            )
        if not negative_posts:
            st.markdown('<div style="color: #444; padding: 20px;">No negative mentions</div>', unsafe_allow_html=True)
    
    with feed_col3:
        st.markdown(f'<div class="section-header">NEUTRAL FEED <span class="neutral">—</span></div>', unsafe_allow_html=True)
        for post in neutral_posts:
            render_feed_item(
                post['subreddit'],
                "",
                post['content'],
                "Neutral",
                get_time_ago(post['created_at']),
                post['url']
            )
        if not neutral_posts:
            st.markdown('<div style="color: #444; padding: 20px;">No neutral mentions</div>', unsafe_allow_html=True)
    
    with feed_col4:
        st.markdown(f'<div class="section-header">SOURCES</div>', unsafe_allow_html=True)
        for source in sources[:6]:
            pos_pct = (source['positive'] / source['total'] * 100) if source['total'] > 0 else 0
            neg_pct = (source['negative'] / source['total'] * 100) if source['total'] > 0 else 0
            
            color = "#00ff88" if pos_pct > neg_pct else "#ff4444" if neg_pct > pos_pct else "#888"
            
            st.markdown(f"""
            <div class="feed-item">
                <div style="display: flex; justify-content: space-between; align-items: center;">
                    <div>
                        <div style="color: #fff; font-size: 13px;">{source['subreddit']}</div>
                        <div style="color: #444; font-size: 10px;">{source['total']} mentions</div>
                    </div>
                    <div style="color: {color}; font-size: 14px; font-weight: bold;">
                        {pos_pct:.0f}%↑
                    </div>
                </div>
            </div>
            """, unsafe_allow_html=True)
    
    st.markdown("<br>", unsafe_allow_html=True)
    
    # === BOTTOM ROW: Advisor + Chart ===
    bottom_left, bottom_right = st.columns([1, 2])
    
    with bottom_left:
        st.markdown('<div class="section-header">🧠 ASK THE ADVISOR</div>', unsafe_allow_html=True)
        
        # Initialize session state
        if 'advisor_response' not in st.session_state:
            st.session_state.advisor_response = None
        
        advisor_question = st.text_input(
            "",
            placeholder="What should I do based on current sentiment?",
            key="advisor_input",
            label_visibility="collapsed"
        )
        
        col_btn1, col_btn2 = st.columns(2)
        with col_btn1:
            if st.button("⚡ QUICK", use_container_width=True):
                if advisor_question:
                    with st.spinner(""):
                        try:
                            from processors.advisor import AdvisoryAgent
                            agent = AdvisoryAgent()
                            st.session_state.advisor_response = agent.quick_advice(advisor_question)
                        except Exception as e:
                            st.session_state.advisor_response = f"Error: {e}"
        
        with col_btn2:
            if st.button("📊 FULL REPORT", use_container_width=True):
                with st.spinner(""):
                    try:
                        from processors.advisor import AdvisoryAgent
                        agent = AdvisoryAgent()
                        result = agent.analyze_topic("sentiment", days=7)
                        st.session_state.advisor_response = result['advisory_report']
                    except Exception as e:
                        st.session_state.advisor_response = f"Error: {e}"
        
        if st.session_state.advisor_response:
            st.markdown(f"""
            <div style="background: #111; border: 1px solid #222; padding: 16px; 
                        border-radius: 4px; margin-top: 12px; color: #ccc; font-size: 12px;
                        max-height: 300px; overflow-y: auto;">
                {st.session_state.advisor_response.replace(chr(10), '<br>')}
            </div>
            """, unsafe_allow_html=True)
    
    with bottom_right:
        st.markdown('<div class="section-header">📈 SENTIMENT TIMELINE</div>', unsafe_allow_html=True)
        
        if trends:
            df = pd.DataFrame(trends)
            
            fig = go.Figure()
            
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["positive"],
                mode="lines+markers",
                name="Positive",
                line=dict(color="#00ff88", width=2),
                fill="tozeroy",
                fillcolor="rgba(0, 255, 136, 0.1)"
            ))
            
            fig.add_trace(go.Scatter(
                x=df["date"], y=df["negative"],
                mode="lines+markers",
                name="Negative",
                line=dict(color="#ff4444", width=2),
                fill="tozeroy",
                fillcolor="rgba(255, 68, 68, 0.1)"
            ))
            
            fig.update_layout(
                plot_bgcolor="#0a0a0a",
                paper_bgcolor="#0a0a0a",
                font=dict(color="#666", family="monospace"),
                legend=dict(
                    orientation="h",
                    yanchor="bottom",
                    y=1.02,
                    xanchor="right",
                    x=1,
                    font=dict(color="#888")
                ),
                margin=dict(l=0, r=0, t=30, b=0),
                height=280,
                xaxis=dict(
                    showgrid=True,
                    gridcolor="#222",
                    linecolor="#333"
                ),
                yaxis=dict(
                    showgrid=True,
                    gridcolor="#222",
                    linecolor="#333"
                ),
                hovermode="x unified"
            )
            
            st.plotly_chart(fig, use_container_width=True, config={'displayModeBar': False})
        else:
            st.markdown('<div style="color: #444; padding: 40px; text-align: center;">No trend data available</div>', unsafe_allow_html=True)
    
    # Footer
    st.markdown("""
    <div style="text-align: center; color: #333; padding: 20px; font-size: 10px;">
        SOCIAL INTELLIGENCE TERMINAL v2.0 • LIVE DATA • ADVISORY AGENT ENABLED
    </div>
    """, unsafe_allow_html=True)


if __name__ == "__main__":
    main()
