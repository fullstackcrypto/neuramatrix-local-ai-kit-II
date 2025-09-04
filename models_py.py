"""
Database models for NeuraMatrix Local AI Kit
"""
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from sqlalchemy import Column, Integer, String, Text, DateTime, Boolean, ForeignKey, JSON
from sqlalchemy.orm import relationship
import json
from typing import Dict, Any, Optional

db = SQLAlchemy()


class Profile(db.Model):
    """User profile model"""
    __tablename__ = 'profiles'
    
    id = Column(Integer, primary_key=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    display_name = Column(String(100), nullable=False)
    preferences = Column(JSON, default=dict)
    memory_context = Column(Text, default='')
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    is_active = Column(Boolean, default=True, nullable=False)
    
    # Relationships
    conversations = relationship('Conversation', backref='profile', lazy='dynamic', cascade='all, delete-orphan')
    uploads = relationship('FileUpload', backref='profile', lazy='dynamic', cascade='all, delete-orphan')
    
    def __repr__(self):
        return f'<Profile {self.username}>'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert profile to dictionary"""
        return {
            'id': self.id,
            'username': self.username,
            'display_name': self.display_name,
            'preferences': self.preferences or {},
            'memory_context': self.memory_context,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat(),
            'is_active': self.is_active
        }
    
    def update_preferences(self, preferences: Dict[str, Any]):
        """Safely update user preferences"""
        current_prefs = self.preferences or {}
        current_prefs.update(preferences)
        self.preferences = current_prefs
        self.updated_at = datetime.utcnow()
    
    def add_memory(self, memory_item: str):
        """Add to memory context with size limit"""
        current_memory = self.memory_context or ''
        new_memory = f"{current_memory}\n{datetime.utcnow().isoformat()}: {memory_item}"
        
        # Keep only last 5000 characters to prevent excessive growth
        if len(new_memory) > 5000:
            new_memory = new_memory[-5000:]
        
        self.memory_context = new_memory
        self.updated_at = datetime.utcnow()


class Conversation(db.Model):
    """Conversation history model"""
    __tablename__ = 'conversations'
    
    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey('profiles.id'), nullable=False, index=True)
    session_id = Column(String(100), nullable=False, index=True)
    user_message = Column(Text, nullable=False)
    ai_response = Column(Text)
    model_used = Column(String(50), nullable=False)
    response_time = Column(Integer)  # milliseconds
    timestamp = Column(DateTime, default=datetime.utcnow, nullable=False, index=True)
    metadata = Column(JSON, default=dict)
    
    def __repr__(self):
        return f'<Conversation {self.id} for Profile {self.profile_id}>'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert conversation to dictionary"""
        return {
            'id': self.id,
            'profile_id': self.profile_id,
            'session_id': self.session_id,
            'user_message': self.user_message,
            'ai_response': self.ai_response,
            'model_used': self.model_used,
            'response_time': self.response_time,
            'timestamp': self.timestamp.isoformat(),
            'metadata': self.metadata or {}
        }


class FileUpload(db.Model):
    """File upload tracking model"""
    __tablename__ = 'file_uploads'
    
    id = Column(Integer, primary_key=True)
    profile_id = Column(Integer, ForeignKey('profiles.id'), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    file_size = Column(Integer, nullable=False)
    file_type = Column(String(50), nullable=False)
    upload_timestamp = Column(DateTime, default=datetime.utcnow, nullable=False)
    processed = Column(Boolean, default=False, nullable=False)
    summary = Column(Text)
    file_hash = Column(String(64), nullable=False, index=True)  # SHA-256 hash
    
    def __repr__(self):
        return f'<FileUpload {self.original_filename} by Profile {self.profile_id}>'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert file upload to dictionary"""
        return {
            'id': self.id,
            'profile_id': self.profile_id,
            'original_filename': self.original_filename,
            'stored_filename': self.stored_filename,
            'file_size': self.file_size,
            'file_type': self.file_type,
            'upload_timestamp': self.upload_timestamp.isoformat(),
            'processed': self.processed,
            'summary': self.summary,
            'file_hash': self.file_hash
        }


class PluginState(db.Model):
    """Plugin state tracking model"""
    __tablename__ = 'plugin_states'
    
    id = Column(Integer, primary_key=True)
    plugin_name = Column(String(100), unique=True, nullable=False, index=True)
    enabled = Column(Boolean, default=False, nullable=False)
    configuration = Column(JSON, default=dict)
    last_used = Column(DateTime)
    error_count = Column(Integer, default=0)
    last_error = Column(Text)
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    updated_at = Column(DateTime, default=datetime.utcnow, onupdate=datetime.utcnow)
    
    def __repr__(self):
        return f'<PluginState {self.plugin_name}>'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert plugin state to dictionary"""
        return {
            'id': self.id,
            'plugin_name': self.plugin_name,
            'enabled': self.enabled,
            'configuration': self.configuration or {},
            'last_used': self.last_used.isoformat() if self.last_used else None,
            'error_count': self.error_count,
            'last_error': self.last_error,
            'created_at': self.created_at.isoformat(),
            'updated_at': self.updated_at.isoformat()
        }
    
    def record_error(self, error_message: str):
        """Record plugin error"""
        self.error_count += 1
        self.last_error = error_message
        self.updated_at = datetime.utcnow()
    
    def record_success(self):
        """Record successful plugin usage"""
        self.last_used = datetime.utcnow()
        self.updated_at = datetime.utcnow()


class SystemBackup(db.Model):
    """System backup tracking model"""
    __tablename__ = 'system_backups'
    
    id = Column(Integer, primary_key=True)
    backup_filename = Column(String(255), nullable=False)
    backup_size = Column(Integer, nullable=False)
    backup_type = Column(String(50), nullable=False)  # 'full', 'profiles', 'conversations'
    created_at = Column(DateTime, default=datetime.utcnow, nullable=False)
    checksum = Column(String(64), nullable=False)  # SHA-256 checksum
    metadata = Column(JSON, default=dict)
    
    def __repr__(self):
        return f'<SystemBackup {self.backup_filename}>'
    
    def to_dict(self) -> Dict[str, Any]:
        """Convert backup to dictionary"""
        return {
            'id': self.id,
            'backup_filename': self.backup_filename,
            'backup_size': self.backup_size,
            'backup_type': self.backup_type,
            'created_at': self.created_at.isoformat(),
            'checksum': self.checksum,
            'metadata': self.metadata or {}
        }