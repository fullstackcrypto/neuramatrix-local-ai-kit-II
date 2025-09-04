"""
API routes for NeuraMatrix Local AI Kit
Handles JSON API endpoints
"""
import os
import time
import uuid
from flask import Blueprint, request, jsonify, session, current_app
from werkzeug.utils import secure_filename
from app.models import db, Profile, Conversation, FileUpload
from app.services.security_service import SecurityService, SecurityError
from app.services.ai_service import AIService, AIServiceError, ModelNotAvailableError
from app.services.file_service import FileService
import logging

logger = logging.getLogger(__name__)

api_bp = Blueprint('api', __name__)


@api_bp.route('/chat', methods=['POST'])
def chat():
    """Handle chat messages"""
    try:
        # Get JSON data
        data = request.get_json()
        if not data:
            return jsonify({'error': 'No data provided'}), 400
        
        # Validate required fields
        message = data.get('message', '').strip()
        if not message:
            return jsonify({'error': 'Message cannot be empty'}), 400
        
        # Get profile
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        profile = Profile.query.get(profile_id)
        if not profile or not profile.is_active:
            return jsonify({'error': 'Invalid profile'}), 401
        
        # Security validation
        sanitized_message = SecurityService.sanitize_input(message)
        if SecurityService.check_sql_injection(sanitized_message):
            SecurityService.log_security_event(
                'sql_injection_attempt',
                {'message': message[:100], 'profile_id': profile_id},
                'critical'
            )
            return jsonify({'error': 'Invalid input detected'}), 400
        
        # Get AI service
        ai_service = AIService(current_app.config)
        
        # Generate session ID
        session_id = data.get('session_id') or str(uuid.uuid4())
        
        # Get model preference
        model = data.get('model') or profile.preferences.get('preferred_model', current_app.config['DEFAULT_MODEL'])
        
        try:
            # Generate AI response with context
            context = profile.memory_context or ''
            start_time = time.time()
            
            ai_result = ai_service.generate_with_context(
                sanitized_message, 
                context, 
                model=model,
                temperature=data.get('temperature', 0.7),
                max_tokens=data.get('max_tokens', 500)
            )
            
            response_time = int((time.time() - start_time) * 1000)
            
            # Save conversation
            conversation = Conversation(
                profile_id=profile.id,
                session_id=session_id,
                user_message=sanitized_message,
                ai_response=ai_result['response'],
                model_used=model,
                response_time=response_time,
                metadata={
                    'temperature': data.get('temperature', 0.7),
                    'cached': ai_result.get('cached', False),
                    'total_duration': ai_result.get('total_duration', 0)
                }
            )
            
            db.session.add(conversation)
            
            # Update profile memory if enabled
            if profile.preferences.get('enable_memory', True):
                profile.add_memory(f"User: {sanitized_message}\nAssistant: {ai_result['response']}")
            
            db.session.commit()
            
            return jsonify({
                'success': True,
                'response': ai_result['response'],
                'session_id': session_id,
                'model': model,
                'response_time': response_time,
                'conversation_id': conversation.id,
                'cached': ai_result.get('cached', False)
            })
            
        except ModelNotAvailableError as e:
            logger.error(f"Model not available: {e}")
            return jsonify({'error': f'AI model not available: {str(e)}'}), 503
        
        except AIServiceError as e:
            logger.error(f"AI service error: {e}")
            return jsonify({'error': 'AI service temporarily unavailable'}), 503
        
    except SecurityError as e:
        logger.warning(f"Security error in chat: {e}")
        return jsonify({'error': 'Security validation failed'}), 400
    
    except Exception as e:
        logger.error(f"Unexpected error in chat: {e}")
        return jsonify({'error': 'Internal server error'}), 500


@api_bp.route('/upload', methods=['POST'])
def upload_file():
    """Handle file uploads"""
    try:
        # Check if file is in request
        if 'file' not in request.files:
            return jsonify({'error': 'No file provided'}), 400
        
        file = request.files['file']
        if file.filename == '':
            return jsonify({'error': 'No file selected'}), 400
        
        # Get profile
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        profile = Profile.query.get(profile_id)
        if not profile or not profile.is_active:
            return jsonify({'error': 'Invalid profile'}), 401
        
        # Validate filename
        is_valid, result = SecurityService.validate_filename(file.filename)
        if not is_valid:
            return jsonify({'error': result}), 400
        
        secured_filename = result
        
        # Check file extension
        allowed_extensions = current_app.config['ALLOWED_EXTENSIONS']
        extension = secured_filename.rsplit('.', 1)[1].lower()
        if extension not in allowed_extensions:
            return jsonify({'error': f'File type not allowed: {extension}'}), 400
        
        # Use file service
        file_service = FileService(current_app.config)
        
        try:
            # Process file upload
            upload_result = file_service.process_upload(file, profile.id)
            
            # Generate summary using AI
            ai_service = AIService(current_app.config)
            
            if upload_result['content']:
                try:
                    summary = ai_service.summarize_text(upload_result['content'])
                    upload_result['summary'] = summary
                    
                    # Update database record with summary
                    file_upload = FileUpload.query.get(upload_result['file_id'])
                    if file_upload:
                        file_upload.summary = summary
                        file_upload.processed = True
                        db.session.commit()
                        
                except Exception as e:
                    logger.warning(f"Failed to generate summary: {e}")
                    upload_result['summary'] = "Summary generation failed"
            
            return jsonify({
                'success': True,
                'file_id': upload_result['file_id'],
                'filename': upload_result['filename'],
                'file_size': upload_result['file_size'],
                'file_type': upload_result['file_type'],
                'summary': upload_result.get('summary', 'No summary available'),
                'content_preview': upload_result['content'][:500] if upload_result['content'] else None
            })
            
        except Exception as e:
            logger.error(f"File processing failed: {e}")
            return jsonify({'error': 'File processing failed'}), 500
        
    except Exception as e:
        logger.error(f"Upload error: {e}")
        return jsonify({'error': 'Upload failed'}), 500


@api_bp.route('/conversations', methods=['GET'])
def get_conversations():
    """Get conversation history"""
    try:
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        # Pagination
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 20, type=int), 100)  # Max 100 per page
        session_id = request.args.get('session_id')
        
        query = Conversation.query.filter_by(profile_id=profile_id)
        
        if session_id:
            query = query.filter_by(session_id=session_id)
        
        conversations = query.order_by(
            Conversation.timestamp.desc()
        ).paginate(
            page=page, 
            per_page=per_page, 
            error_out=False
        )
        
        return jsonify({
            'success': True,
            'conversations': [conv.to_dict() for conv in conversations.items],
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': conversations.total,
                'pages': conversations.pages,
                'has_next': conversations.has_next,
                'has_prev': conversations.has_prev
            }
        })
        
    except Exception as e:
        logger.error(f"Failed to get conversations: {e}")
        return jsonify({'error': 'Failed to retrieve conversations'}), 500


@api_bp.route('/conversations/<int:conversation_id>', methods=['DELETE'])
def delete_conversation(conversation_id):
    """Delete a specific conversation"""
    try:
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        conversation = Conversation.query.filter_by(
            id=conversation_id, 
            profile_id=profile_id
        ).first()
        
        if not conversation:
            return jsonify({'error': 'Conversation not found'}), 404
        
        db.session.delete(conversation)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Conversation deleted'})
        
    except Exception as e:
        logger.error(f"Failed to delete conversation: {e}")
        return jsonify({'error': 'Failed to delete conversation'}), 500


@api_bp.route('/files', methods=['GET'])
def get_files():
    """Get uploaded files"""
    try:
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        page = request.args.get('page', 1, type=int)
        per_page = min(request.args.get('per_page', 20, type=int), 100)
        
        files = FileUpload.query.filter_by(
            profile_id=profile_id
        ).order_by(
            FileUpload.upload_timestamp.desc()
        ).paginate(
            page=page, 
            per_page=per_page, 
            error_out=False
        )
        
        return jsonify({
            'success': True,
            'files': [file.to_dict() for file in files.items],
            'pagination': {
                'page': page,
                'per_page': per_page,
                'total': files.total,
                'pages': files.pages,
                'has_next': files.has_next,
                'has_prev': files.has_prev
            }
        })
        
    except Exception as e:
        logger.error(f"Failed to get files: {e}")
        return jsonify({'error': 'Failed to retrieve files'}), 500


@api_bp.route('/files/<int:file_id>', methods=['DELETE'])
def delete_file(file_id):
    """Delete an uploaded file"""
    try:
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        file_upload = FileUpload.query.filter_by(
            id=file_id, 
            profile_id=profile_id
        ).first()
        
        if not file_upload:
            return jsonify({'error': 'File not found'}), 404
        
        # Delete physical file
        file_service = FileService(current_app.config)
        file_service.delete_file(file_upload.stored_filename)
        
        # Delete database record
        db.session.delete(file_upload)
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'File deleted'})
        
    except Exception as e:
        logger.error(f"Failed to delete file: {e}")
        return jsonify({'error': 'Failed to delete file'}), 500


@api_bp.route('/models', methods=['GET'])
def get_models():
    """Get available AI models"""
    try:
        ai_service = AIService(current_app.config)
        models = ai_service.list_available_models()
        
        return jsonify({
            'success': True,
            'models': models,
            'default_model': current_app.config['DEFAULT_MODEL']
        })
        
    except Exception as e:
        logger.error(f"Failed to get models: {e}")
        return jsonify({'error': 'Failed to retrieve models'}), 500


@api_bp.route('/clear_memory', methods=['POST'])
def clear_memory():
    """Clear profile memory context"""
    try:
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        profile = Profile.query.get(profile_id)
        if not profile:
            return jsonify({'error': 'Profile not found'}), 404
        
        profile.memory_context = ''
        db.session.commit()
        
        return jsonify({'success': True, 'message': 'Memory cleared'})
        
    except Exception as e:
        logger.error(f"Failed to clear memory: {e}")
        return jsonify({'error': 'Failed to clear memory'}), 500


@api_bp.route('/export_data', methods=['GET'])
def export_data():
    """Export user data"""
    try:
        profile_id = session.get('profile_id')
        if not profile_id:
            return jsonify({'error': 'No profile selected'}), 401
        
        profile = Profile.query.get(profile_id)
        if not profile:
            return jsonify({'error': 'Profile not found'}), 404
        
        # Get all user data
        conversations = Conversation.query.filter_by(profile_id=profile_id).all()
        files = FileUpload.query.filter_by(profile_id=profile_id).all()
        
        export_data = {
            'profile': profile.to_dict(),
            'conversations': [conv.to_dict() for conv in conversations],
            'files': [file.to_dict() for file in files],
            'export_timestamp': time.time()
        }
        
        return jsonify({
            'success': True,
            'data': export_data
        })
        
    except Exception as e:
        logger.error(f"Failed to export data: {e}")
        return jsonify({'error': 'Failed to export data'}), 500


@api_bp.route('/system/status', methods=['GET'])
def system_status():
    """Get system status"""
    try:
        # Get AI service status
        ai_service = AIService(current_app.config)
        ai_status = ai_service.health_check()
        
        # Get cache stats
        cache_stats = ai_service.get_cache_stats()
        
        # Get database stats
        profile_count = Profile.query.filter_by(is_active=True).count()
        conversation_count = Conversation.query.count()
        file_count = FileUpload.query.count()
        
        status = {
            'success': True,
            'system': {
                'status': 'operational',
                'version': '2.0.0',
                'uptime': time.time()  # Simplified uptime
            },
            'ai_service': ai_status,
            'cache': cache_stats,
            'database': {
                'profiles': profile_count,
                'conversations': conversation_count,
                'files': file_count
            }
        }
        
        return jsonify(status)
        
    except Exception as e:
        logger.error(f"Failed to get system status: {e}")
        return jsonify({'error': 'Failed to get system status'}), 500


@api_bp.route('/validate_input', methods=['POST'])
def validate_input():
    """Validate user input for security"""
    try:
        data = request.get_json()
        if not data or 'input' not in data:
            return jsonify({'error': 'No input provided'}), 400
        
        user_input = data['input']
        input_type = data.get('type', 'text')
        
        if input_type == 'text':
            sanitized = SecurityService.sanitize_input(user_input)
            has_sql_injection = SecurityService.check_sql_injection(user_input)
            
            return jsonify({
                'success': True,
                'original': user_input,
                'sanitized': sanitized,
                'safe': not has_sql_injection,
                'warnings': ['Potential SQL injection detected'] if has_sql_injection else []
            })
        
        elif input_type == 'json':
            is_valid, result = SecurityService.validate_json_input(user_input)
            
            return jsonify({
                'success': True,
                'valid': is_valid,
                'result': result if is_valid else None,
                'error': result if not is_valid else None
            })
        
        else:
            return jsonify({'error': 'Unsupported input type'}), 400
            
    except Exception as e:
        logger.error(f"Input validation failed: {e}")
        return jsonify({'error': 'Validation failed'}), 500