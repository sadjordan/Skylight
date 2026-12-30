import 'package:material_ui/material_ui.dart';
import 'package:skylight_mobile/features/playlists/domain/playlist.dart';

class PlaylistDetails {
  const PlaylistDetails({required this.name, required this.description});

  final String name;
  final String description;
}

class PlaylistEditorDialog extends StatefulWidget {
  const PlaylistEditorDialog({this.playlist, super.key});

  final Playlist? playlist;

  @override
  State<PlaylistEditorDialog> createState() => _PlaylistEditorDialogState();
}

class _PlaylistEditorDialogState extends State<PlaylistEditorDialog> {
  late final TextEditingController _nameController;
  late final TextEditingController _descriptionController;

  @override
  void initState() {
    super.initState();
    _nameController = TextEditingController(text: widget.playlist?.name ?? '');
    _descriptionController = TextEditingController(
      text: widget.playlist?.description ?? '',
    );
  }

  @override
  void dispose() {
    _nameController.dispose();
    _descriptionController.dispose();
    super.dispose();
  }

  @override
  Widget build(BuildContext context) {
    return AlertDialog(
      title: Text(
        widget.playlist == null ? 'Create playlist' : 'Edit playlist',
      ),
      content: Column(
        mainAxisSize: MainAxisSize.min,
        children: [
          TextField(
            controller: _nameController,
            autofocus: true,
            textCapitalization: TextCapitalization.sentences,
            decoration: const InputDecoration(labelText: 'Name'),
          ),
          const SizedBox(height: 12),
          TextField(
            controller: _descriptionController,
            minLines: 2,
            maxLines: 4,
            decoration: const InputDecoration(
              labelText: 'Description (optional)',
            ),
          ),
        ],
      ),
      actions: [
        TextButton(
          onPressed: () => Navigator.pop(context),
          child: const Text('Cancel'),
        ),
        FilledButton(
          onPressed: () => Navigator.pop(
            context,
            PlaylistDetails(
              name: _nameController.text,
              description: _descriptionController.text,
            ),
          ),
          child: const Text('Save'),
        ),
      ],
    );
  }
}
